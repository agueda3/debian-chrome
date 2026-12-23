"""Run from the project root with python3 -m unittest discover -s tests -v."""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path

from aiohttp import BasicAuth, WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer
from yarl import URL

from src.gateway import create_app


PASSWORD = "gateway-test-password"
LOGIN = BasicAuth("chrome", PASSWORD)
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
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name in (*ASSETS.values(), "novnc/private.js", "novnc/core/secret.txt"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf-8")

        self.socket_path = str(root / "vnc.sock")
        app = create_app(PASSWORD, self.socket_path, root / "web", root / "novnc")
        self.client = TestClient(TestServer(app))
        self.addAsyncCleanup(self.client.close)
        await self.client.start_server()
        self.origin = str(self.client.make_url("/").origin())

    async def test_all_assets_require_login(self):
        for url in ASSETS:
            with self.subTest(url=url):
                async with self.client.get(url) as response:
                    self.assertEqual(response.status, 401)
                    self.assertTrue(response.headers["WWW-Authenticate"].startswith("Basic"))

    async def test_bad_credentials(self):
        for auth in (BasicAuth("chrome", "incorrect"), BasicAuth("other", PASSWORD)):
            with self.subTest(user=auth.login):
                async with self.client.get("/", auth=auth) as response:
                    self.assertEqual(response.status, 401)

    async def test_custom_utf8_password(self):
        root = Path(self.socket_path).parent
        password = "测试密码 @!$#\\"
        app = create_app(password, self.socket_path, root / "web", root / "novnc")
        async with TestClient(TestServer(app)) as client:
            auth = BasicAuth("chrome", password, encoding="utf-8")
            async with client.get("/", auth=auth) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                await response.read()

    async def test_authenticated_assets(self):
        for url, name in ASSETS.items():
            with self.subTest(url=url):
                async with self.client.get(url, auth=LOGIN) as response:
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
                async with self.client.get(URL(path, encoded=True), auth=LOGIN) as response:
                    self.assertIn(response.status, (400, 403, 404))

    async def assert_ws_rejected(self, status, **kwargs):
        with self.assertRaises(WSServerHandshakeError) as error:
            async with self.client.ws_connect("/ws", **kwargs):
                self.fail("Unexpected WebSocket upgrade")
        self.assertEqual(error.exception.status, status)

    async def test_websocket_authentication(self):
        await self.assert_ws_rejected(401, origin=self.origin)
        await self.assert_ws_rejected(401, origin=self.origin, auth=BasicAuth("chrome", "wrong"))

    async def test_websocket_origin(self):
        for origin in (None, "null", "http://example.org", self.origin.replace("http:", "https:")):
            with self.subTest(origin=origin):
                await self.assert_ws_rejected(403, origin=origin, auth=LOGIN)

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
            async with self.client.ws_connect("/ws", auth=LOGIN, origin=self.origin) as ws:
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


if __name__ == "__main__":
    unittest.main()
