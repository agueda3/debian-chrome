"""Authenticated HTTP + WebSocket endpoint for a local, socket-only display."""
import asyncio
import hmac
import json
import os
from pathlib import Path
import re
import socket
import ssl
from time import monotonic

from aiohttp import BasicAuth, WSMsgType, web

SOCKET = "/run/debian-chrome/screen.sock"
WEB = Path(__file__).parent / "web"
NOVNC = Path("/usr/share/novnc")
BROWSER = "/run/debian-chrome/clear.sock"
TELEGRAM = "/run/debian-chrome-telegram/clear.sock"
CLEAR_REQUESTS = {
    # Older clients use "browser" for Chromium alone.
    "browser": ((BROWSER, b"clear\n"),),
    "chrome": ((BROWSER, b"chrome\n"),),
    "telegram": ((TELEGRAM, b"clear\n"),),
    "all": ((BROWSER, b"both\n"), (TELEGRAM, b"clear\n")),
    "restart": ((TELEGRAM, b"clear\n"), (BROWSER, b"reset\n")),
}


async def clear_profiles(scope):
    # Socket names and the entire wire protocol are fixed, independent of user input.
    if not isinstance(scope, str) or scope not in CLEAR_REQUESTS:
        raise ValueError("Invalid profile scope")
    failure = None
    for path, command in CLEAR_REQUESTS[scope]:
        try:
            async with asyncio.timeout(40):
                reader, writer = await asyncio.open_unix_connection(path)
                try:
                    writer.write(command)
                    await writer.drain()
                    if await reader.readline() != b"ok\n":
                        raise OSError("Profile cleanup failed")
                finally:
                    writer.close()
                    await asyncio.wait_for(writer.wait_closed(), 1)
        except (OSError, ValueError) as error:
            # A request for all profiles should still reach the other service.
            if scope != "all":
                raise
            failure = error
    if failure is not None:
        raise failure


def scope_object(pairs):
    # Reject duplicate keys before JSON decoding can silently discard one.
    if len(pairs) != 1 or pairs[0][0] != "scope":
        raise ValueError("Expected one scope")
    return dict(pairs)


async def relay(ws, reader, writer):
    async def from_screen():
        while chunk := await reader.read(65536):
            await ws.send_bytes(chunk)

    async def from_client():
        async for message in ws:
            if message.type != WSMsgType.BINARY:
                break
            writer.write(message.data)
            await writer.drain()

    tasks = [asyncio.create_task(f()) for f in (from_screen, from_client)]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def create_app(password: str, socket_path: str, web_root: Path, novnc_root: Path, access_path: str):
    if not password:
        raise ValueError("Missing password")
    if not isinstance(access_path, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", access_path):
        raise ValueError("Invalid access path")
    prefix = f"/{access_path}/"
    expected = BasicAuth("chrome", password, encoding="utf-8").encode().encode("ascii")

    # Only the bundled client and JS modules shipped by Debian are served.
    assets = {"": web_root / "index.html",
              "client.js": web_root / "client.js",
              "style.css": web_root / "style.css"}
    for folder in ("core", "vendor"):
        for path in (novnc_root / folder).rglob("*.js"):
            assets[path.relative_to(novnc_root).as_posix()] = path

    @web.middleware
    async def authenticate(request, handler):
        # Check the unmodified target before offering a Basic challenge. Neither
        # the static assets nor the WebSocket endpoint use URL escapes or queries.
        raw = request.raw_path
        # Reject legacy asset URLs even if the chosen directory is core or vendor.
        if (not raw.startswith(prefix) or raw[1:] in assets or raw != request.path or "%" in raw
                or "\\" in raw or "//" in raw or any(s in (".", "..") for s in raw.split("/"))):
            raise web.HTTPForbidden()
        provided = request.headers.getall("Authorization", [])
        if len(provided) != 1 or not hmac.compare_digest(expected, provided[0].encode("utf-8", "replace")):
            raise web.HTTPUnauthorized(headers={
                "WWW-Authenticate": 'Basic realm="debian-chrome", charset="UTF-8"'
            })
        return await handler(request)

    async def headers(request, response):
        response.headers.update({
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": (
                "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; connect-src 'self' ws: wss:; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            ),
        })

    async def static(request):
        path = assets.get(request.raw_path[len(prefix):])
        if not path:
            raise web.HTTPNotFound()
        return web.FileResponse(path)

    def require_same_origin(request):
        hosts = request.headers.getall("Host", [])
        if (len(hosts) != 1 or not hosts[0]
                or request.headers.getall("Origin", []) != [f"{request.scheme}://{hosts[0]}"]):
            raise web.HTTPForbidden()

    clearing = asyncio.Lock()
    last_success = {}

    async def clear(request):
        require_same_origin(request)
        if (request.headers.getall("Sec-Fetch-Site", []) not in ([], ["same-origin"])
                or request.headers.getall("X-Debian-Chrome", []) != ["clear"]):
            raise web.HTTPForbidden()
        if (len(request.headers.getall("Content-Type", [])) != 1
                or request.content_type != "application/json" or "Content-Encoding" in request.headers):
            raise web.HTTPUnsupportedMediaType()
        try:
            data = json.loads((await request.read()).decode("utf-8"), object_pairs_hook=scope_object)
        except ValueError:
            raise web.HTTPBadRequest() from None
        scope = data.get("scope") if isinstance(data, dict) else None
        if not isinstance(scope, str) or scope not in CLEAR_REQUESTS:
            raise web.HTTPBadRequest()
        if clearing.locked() or (scope in last_success and monotonic() - last_success[scope] < 2):
            raise web.HTTPConflict()
        async with clearing:
            try:
                await clear_profiles(scope)
            except Exception:
                raise web.HTTPServiceUnavailable() from None
            last_success[scope] = monotonic()
        return web.Response(status=204)

    async def screen(request):
        require_same_origin(request)
        ws = web.WebSocketResponse(compress=False, heartbeat=30, timeout=3)
        if not ws.can_prepare(request).ok:
            raise web.HTTPBadRequest()
        try:
            reader, writer = await asyncio.open_unix_connection(socket_path)
        except OSError as error:
            raise web.HTTPServiceUnavailable() from error
        try:
            await ws.prepare(request)
            await relay(ws, reader, writer)
        finally:
            writer.close()
        await ws.close()
        return ws

    app = web.Application(middlewares=[authenticate], client_max_size=256)
    app.on_response_prepare.append(headers)
    app.router.add_post(prefix + "clear", clear)
    app.router.add_get(prefix + "ws", screen)
    app.router.add_get(prefix + "{asset:.*}", static)
    return app


def main():
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    password = (credentials / "password").read_text(encoding="utf-8").rstrip("\n")
    access_path = (credentials / "access-path").read_text(encoding="ascii").removesuffix("\n")
    tls = None
    if os.environ["TLS"] == "yes":
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(credentials / "cert", credentials / "key")
    hosts = ["0.0.0.0"]
    if socket.has_ipv6 and Path("/proc/net/if_inet6").exists():
        hosts.append("::")
    web.run_app(create_app(password, SOCKET, WEB, NOVNC, access_path),
                host=hosts, port=int(os.environ["PORT"]), ssl_context=tls,
                shutdown_timeout=2, access_log=None, print=None)


if __name__ == "__main__":
    main()
