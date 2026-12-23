"""Run from the project root with python3 -m unittest discover -s tests -v."""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, call, patch

from aiohttp import BasicAuth, WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer
from yarl import URL

from src import check, gateway
from src.gateway import create_app


PASSWORD = "gateway-test-password"
LOGIN = BasicAuth("chrome", PASSWORD)
ACCESS_PATH = "Desk_13-test"
PREFIX = "/" + ACCESS_PATH
CLEAR = PREFIX + "/clear"
ASSETS = {
    "/": "web/index.html",
    "/client.js": "web/client.js",
    "/style.css": "web/style.css",
    "/core/rfb.js": "novnc/core/rfb.js",
    "/core/input/keysym.js": "novnc/core/input/keysym.js",
    "/vendor/pako/lib/zlib/inflate.js": "novnc/vendor/pako/lib/zlib/inflate.js",
}


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # HTTP tests must never reach a host's real profile services.
        cleanup = patch.object(gateway, "clear_profiles", new_callable=AsyncMock)
        self.clear_profiles = cleanup.start()
        self.addCleanup(cleanup.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name in (*ASSETS.values(), "novnc/private.js", "novnc/core/secret.txt"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf-8")

        self.socket_path = str(root / "vnc.sock")
        app = create_app(PASSWORD, self.socket_path, root / "web", root / "novnc", ACCESS_PATH)
        self.client = TestClient(TestServer(app))
        self.addAsyncCleanup(self.client.close)
        await self.client.start_server()
        self.origin = str(self.client.make_url("/").origin())
        self.clear_headers = {"Origin": self.origin, "X-Debian-Chrome": "clear",
                              "Content-Type": "application/json"}

    async def request_clear(self, *, path=CLEAR, method="POST", headers=None,
                            auth=LOGIN, data=b'{"scope":"all"}'):
        if headers is None:
            headers = self.clear_headers
        async with self.client.request(method, path, headers=headers, auth=auth,
                                       data=data, allow_redirects=False) as response:
            return response.status, await response.read()

    async def test_clear_scopes(self):
        for scope in ("browser", "chrome", "telegram", "all", "restart"):
            with self.subTest(scope=scope):
                headers = self.clear_headers.copy()
                if scope != "browser":
                    headers["Sec-Fetch-Site"] = "same-origin"
                result = await self.request_clear(headers=headers, data=f'{{"scope":"{scope}"}}')
                self.assertEqual(result, (204, b""))
        self.assertEqual(self.clear_profiles.await_args_list,
                         [call("browser"), call("chrome"), call("telegram"), call("all"), call("restart")])

    async def test_clear_cooldown_is_per_scope(self):
        with patch.object(gateway, "monotonic", return_value=10) as clock:
            self.assertEqual((await self.request_clear())[0], 204)
            self.assertEqual((await self.request_clear(data=b'{"scope":"restart"}'))[0], 204)
            clock.return_value = 11.99
            self.assertEqual((await self.request_clear())[0], 409)
            self.assertEqual((await self.request_clear(data=b'{"scope":"restart"}'))[0], 409)
            clock.return_value = 12
            self.assertEqual((await self.request_clear())[0], 204)
        self.assertEqual(self.clear_profiles.await_args_list, [call("all"), call("restart"), call("all")])

    async def test_clear_path_login_and_method(self):
        for path in ("/clear", "/wrong/clear", CLEAR + "?scope=browser", PREFIX + "//clear"):
            with self.subTest(path=path):
                self.assertEqual((await self.request_clear(path=path))[0], 403)
        for auth in (None, BasicAuth("chrome", "wrong")):
            self.assertEqual((await self.request_clear(auth=auth))[0], 401)
        for method in ("GET", "HEAD", "PUT", "DELETE", "OPTIONS"):
            with self.subTest(method=method):
                self.assertIn((await self.request_clear(method=method, data=None))[0], (404, 405))
        self.clear_profiles.assert_not_awaited()

    async def test_clear_rejects_cross_origin_and_ambiguous_headers(self):
        for name, value, status in (
            ("Origin", None, 403), ("Origin", "null", 403),
            ("Origin", "http://other.example", 403),
            ("Origin", self.origin.replace("http:", "https:"), 403),
            ("Host", "other.example", 403), ("Sec-Fetch-Site", "same-site", 403),
            ("Sec-Fetch-Site", "cross-site", 403), ("Sec-Fetch-Site", "none", 403),
            ("X-Debian-Chrome", None, 403), ("X-Debian-Chrome", "other", 403),
            ("Content-Type", None, 415), ("Content-Type", "text/plain", 415),
            ("Content-Type", "application/x-www-form-urlencoded", 415),
        ):
            with self.subTest(name=name, value=value):
                headers = dict(self.clear_headers, **{name: value})
                if value is None:
                    del headers[name]
                self.assertEqual((await self.request_clear(headers=headers))[0], status)
        for name in ("Origin", "X-Debian-Chrome", "Sec-Fetch-Site"):
            with self.subTest(duplicate=name):
                headers = dict(self.clear_headers, **{"Sec-Fetch-Site": "same-origin"})
                duplicate = [*headers.items(), (name, headers[name])]
                self.assertEqual((await self.request_clear(headers=duplicate))[0], 403)
        self.clear_profiles.assert_not_awaited()

    async def test_clear_rejects_invalid_data(self):
        for data in (
            b"", b"{", b"\xff", b"null", b'"browser"', b"[]", b"{}", b'{"scope":true}',
            b'{"scope":[]}', b'{"scope":{"scope":"browser"}}', b'{"scope":"other"}',
            b'{"scope":"../browser"}', b'{"scope":"browser;id"}', b'{"scope":"all","file":"/tmp"}',
            b'{"scope":"browser","scope":"all"}', b'{"scope":"telegram"}{}',
            b'{"scope":"chrome","scope":"browser"}', b'{"scope":"both"}', b'{"scope":"reset"}',
        ):
            with self.subTest(data=data):
                self.assertEqual((await self.request_clear(data=data))[0], 400)
        self.assertEqual((await self.request_clear(data=b" " * 1024 + b'{"scope":"all"}'))[0], 413)
        self.clear_profiles.assert_not_awaited()

    async def test_clear_busy_and_failure_do_not_block_retries(self):
        started, finish = asyncio.Event(), asyncio.Event()

        async def fail(scope):
            started.set()
            await finish.wait()
            raise OSError(f"private socket: {ACCESS_PATH} {PASSWORD}")

        self.clear_profiles.side_effect = fail
        async with asyncio.timeout(5):
            first = asyncio.create_task(self.request_clear())
            try:
                await started.wait()
                self.assertEqual((await self.request_clear(data=b'{"scope":"browser"}'))[0], 409)
                self.clear_profiles.assert_awaited_once_with("all")
            finally:
                finish.set()
            status, body = await first
        self.assertEqual(status, 503)
        for detail in ("private socket", ACCESS_PATH, PASSWORD):
            self.assertNotIn(detail.encode(), body)
        self.clear_profiles.side_effect = None
        self.assertEqual((await self.request_clear())[0], 204)

    async def test_invalid_directory_configuration(self):
        root = Path(self.socket_path).parent
        for value in ("", ".", "..", "/desk", "desk/", "a/b", "a?b", "桌面", "a%2Fb", "a\n", "a" * 97):
            with self.subTest(value=value), self.assertRaises(ValueError):
                create_app(PASSWORD, self.socket_path, root / "web", root / "novnc", value)

    async def test_forbidden_before_authentication(self):
        for url in (*ASSETS, "/ws", PREFIX, PREFIX + "extra/", "/wrong/", "/wrong/client.js"):
            for auth in (None, LOGIN):
                with self.subTest(url=url, authenticated=bool(auth)):
                    async with self.client.get(url, auth=auth, allow_redirects=False) as response:
                        self.assertEqual(response.status, 403)
                        self.assertNotIn("WWW-Authenticate", response.headers)
                        self.assertNotIn(ACCESS_PATH, await response.text())

    async def test_directory_named_like_an_asset_folder(self):
        root = Path(self.socket_path).parent
        for url in ("/core/rfb.js", "/vendor/pako/lib/zlib/inflate.js"):
            directory = url.split("/")[1]
            app = create_app(PASSWORD, self.socket_path, root / "web", root / "novnc", directory)
            async with TestClient(TestServer(app)) as client:
                for auth in (None, LOGIN):
                    async with client.get(url, auth=auth) as response:
                        self.assertEqual(response.status, 403)
                        self.assertNotIn("WWW-Authenticate", response.headers)
                async with client.get(f"/{directory}{url}", auth=LOGIN) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(await response.text(), ASSETS[url])

    async def test_bundled_client_uses_relative_urls(self):
        web = Path(__file__).resolve().parents[1] / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        script = (web / "client.js").read_text(encoding="utf-8")
        self.assertNotRegex(html, r"""(?:href|src)=["']/""")
        self.assertNotRegex(script, r"""(?:from |new URL\()["']/""")
        self.assertIn("new URL('./ws', location.href)", script)

    async def test_noncanonical_raw_requests(self):
        # An HTTP client can normalize dot segments and encoded letters before
        # sending. Use the loopback socket to test the actual request target.
        for path in (
            "/%44esk_13-test/", "/wrong/.." + PREFIX + "/", PREFIX + "%2F",
            PREFIX + "//", PREFIX + "/%77s", PREFIX + "/ws?query",
            PREFIX + "/./ws", PREFIX + "/core/../client.js", PREFIX + "/%2e%2e/ws",
            PREFIX + "/core%2Frfb.js", PREFIX + "/core\\rfb.js",
        ):
            for auth in ("", "Authorization: " + LOGIN.encode() + "\r\n"):
                with self.subTest(path=path, authenticated=bool(auth)):
                    server = self.client.server
                    reader, writer = await asyncio.open_connection(server.host, server.port)
                    try:
                        wire = f"GET {path} HTTP/1.1\r\nHost: localhost\r\n{auth}Connection: close\r\n\r\n"
                        writer.write(wire.encode("ascii"))
                        headers = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 3)
                        self.assertTrue(headers.startswith(b"HTTP/1.1 403 "), headers)
                        self.assertNotIn(b"www-authenticate", headers.lower())
                    finally:
                        writer.close()
                        await writer.wait_closed()

    async def test_all_assets_require_login(self):
        for url in (*ASSETS, "/private.js"):
            with self.subTest(url=url):
                async with self.client.get(PREFIX + url) as response:
                    self.assertEqual(response.status, 401)
                    self.assertTrue(response.headers["WWW-Authenticate"].startswith("Basic"))

    async def test_bad_credentials(self):
        for auth in (BasicAuth("chrome", "incorrect"), BasicAuth("other", PASSWORD)):
            with self.subTest(user=auth.login):
                async with self.client.get(PREFIX + "/", auth=auth) as response:
                    self.assertEqual(response.status, 401)

    async def test_custom_utf8_password(self):
        root = Path(self.socket_path).parent
        password = "测试密码 @!$#\\"
        app = create_app(password, self.socket_path, root / "web", root / "novnc", ACCESS_PATH)
        async with TestClient(TestServer(app)) as client:
            auth = BasicAuth("chrome", password, encoding="utf-8")
            async with client.get(PREFIX + "/", auth=auth) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                await response.read()

    async def test_authenticated_assets(self):
        for url, name in ASSETS.items():
            with self.subTest(url=url):
                async with self.client.get(PREFIX + url, auth=LOGIN) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(await response.text(), name)
                    if url.endswith(".js"):
                        self.assertIn(response.content_type, ("text/javascript", "application/javascript"))

    async def test_path_confinement(self):
        for path in (
            "/private.js",
            "/core/secret.txt",
            "/core/%2e%2e%2fprivate.js",
            "/vendor/pako/%2e%2e%2f%2e%2e%2fprivate.js",
            "/core/%2e%2e%2f%2e%2e%2fweb%2fclient.js",
        ):
            with self.subTest(path=path):
                # Keep the encoded traversal in the request sent to the server.
                async with self.client.get(URL(PREFIX + path, encoded=True), auth=LOGIN) as response:
                    self.assertIn(response.status, (400, 403, 404))

    async def assert_ws_rejected(self, status, path=PREFIX + "/ws", **kwargs):
        with self.assertRaises(WSServerHandshakeError) as error:
            async with self.client.ws_connect(path, **kwargs):
                self.fail("Unexpected WebSocket upgrade")
        self.assertEqual(error.exception.status, status)
        if status == 403:
            self.assertNotIn("WWW-Authenticate", error.exception.headers)

    async def test_websocket_authentication(self):
        for path in ("/ws", "/wrong/ws", PREFIX + "extra/ws"):
            for auth in (None, LOGIN):
                await self.assert_ws_rejected(403, path, origin=self.origin, auth=auth)
        await self.assert_ws_rejected(401, origin=self.origin)
        await self.assert_ws_rejected(401, origin=self.origin, auth=BasicAuth("chrome", "wrong"))

    async def test_websocket_origin(self):
        for origin in (None, "null", "http://example.org", self.origin.replace("http:", "https:")):
            with self.subTest(origin=origin):
                await self.assert_ws_rejected(403, origin=origin, auth=LOGIN)

    async def test_gateway_check_uses_directory(self):
        cfg = Path(self.socket_path).parent
        (cfg / "password").write_text(PASSWORD + "\n", encoding="utf-8")
        (cfg / "access-path").write_text(ACCESS_PATH + "\n", encoding="ascii")
        with patch.object(check, "CONFIG", cfg):
            await check.check(self.origin + "/", gateway_only=True)

    async def test_check_failure_hides_credentials_and_path(self):
        failure = RuntimeError(f"test {ACCESS_PATH} {PASSWORD}")
        with patch.object(check, "check", side_effect=failure), \
                patch.object(check.asyncio, "sleep", new=AsyncMock()), \
                patch.object(check.sys, "argv", ["check.py", self.origin + "/"]), \
                self.assertRaises(SystemExit) as error:
            await check.main()
        self.assertNotIn(ACCESS_PATH, str(error.exception))
        self.assertNotIn(PASSWORD, str(error.exception))

    @unittest.skipIf(os.name == "nt", "asyncio UNIX sockets require Unix")
    async def test_unavailable_backend(self):
        await self.assert_ws_rejected(503, origin=self.origin, auth=LOGIN)

    @unittest.skipIf(os.name == "nt", "asyncio UNIX sockets require Unix")
    async def test_binary_vnc_round_trip(self):
        connected = asyncio.get_running_loop().create_future()
        banner = b"RFB 003.008\n"

        def accept(reader, writer):
            writer.write(banner)
            connected.set_result((reader, writer))

        server = await asyncio.start_unix_server(accept, self.socket_path)
        async with server, asyncio.timeout(5):
            async with self.client.ws_connect(PREFIX + "/ws", auth=LOGIN, origin=self.origin) as ws:
                reader, writer = await connected
                try:
                    self.assertEqual(await ws.receive_bytes(), banner)
                    payload = banner + b"\x00\xff\x80"
                    await ws.send_bytes(payload)
                    self.assertEqual(await reader.readexactly(len(payload)), payload)
                    await ws.close()
                    self.assertEqual(await reader.read(), b"")
                finally:
                    writer.close()
                    await writer.wait_closed()


class ProfileProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        connector = patch.object(asyncio, "open_unix_connection", new=AsyncMock(), create=True)
        self.connect = connector.start()
        self.addCleanup(connector.stop)

    @staticmethod
    def endpoint(reply=b"ok\n"):
        reader, writer = Mock(spec=asyncio.StreamReader), Mock(spec=asyncio.StreamWriter)
        reader.readline.return_value = reply
        return reader, writer

    async def test_fixed_commands_and_socket_order(self):
        browser = "/run/debian-chrome/clear.sock"
        telegram = "/run/debian-chrome-telegram/clear.sock"
        for scope, requests in (
            ("browser", [(browser, b"clear\n")]),
            ("chrome", [(browser, b"chrome\n")]),
            ("telegram", [(telegram, b"clear\n")]),
            ("all", [(browser, b"both\n"), (telegram, b"clear\n")]),
            ("restart", [(telegram, b"clear\n"), (browser, b"reset\n")]),
        ):
            with self.subTest(scope=scope):
                endpoints = [self.endpoint() for _ in requests]
                self.connect.reset_mock()
                self.connect.side_effect = endpoints
                await gateway.clear_profiles(scope)
                self.assertEqual(self.connect.await_args_list, [call(path) for path, _ in requests])
                for (reader, writer), (_, message) in zip(endpoints, requests):
                    writer.write.assert_called_once_with(message)
                    writer.drain.assert_awaited_once()
                    reader.readline.assert_awaited_once()
                    writer.close.assert_called_once()
                    writer.wait_closed.assert_awaited_once()

    async def test_invalid_scope_never_opens_socket(self):
        with self.assertRaises(ValueError):
            await gateway.clear_profiles("../../other")
        self.connect.assert_not_awaited()

    async def test_unavailable_chrome_does_not_fall_back_to_chromium(self):
        reader, writer = self.endpoint(b"")
        self.connect.return_value = (reader, writer)
        with self.assertRaises(OSError):
            await gateway.clear_profiles("chrome")
        self.connect.assert_awaited_once_with("/run/debian-chrome/clear.sock")
        writer.write.assert_called_once_with(b"chrome\n")
        writer.close.assert_called_once()

    async def test_bad_acknowledgement_closes_socket_without_restart(self):
        reader, writer = self.endpoint(b"error\n")
        self.connect.return_value = (reader, writer)
        with self.assertRaises(OSError):
            await gateway.clear_profiles("restart")
        self.connect.assert_awaited_once_with("/run/debian-chrome-telegram/clear.sock")
        writer.close.assert_called_once()
        writer.wait_closed.assert_awaited_once()

    async def test_all_attempts_both_and_propagates_failure(self):
        self.connect.side_effect = [TimeoutError(), self.endpoint()]
        with self.assertRaises(TimeoutError):
            await gateway.clear_profiles("all")
        self.assertEqual(self.connect.await_count, 2)


if __name__ == "__main__":
    unittest.main()
