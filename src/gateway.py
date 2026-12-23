"""Authenticated HTTP + WebSocket endpoint for a local, socket-only display."""
import asyncio
import hmac
import os
from pathlib import Path
import socket
import ssl

from aiohttp import BasicAuth, WSMsgType, web

SOCKET = "/run/debian-chrome/screen.sock"
WEB = Path(__file__).parent / "web"
NOVNC = Path("/usr/share/novnc")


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


def create_app(password: str, socket_path: str, web_root: Path, novnc_root: Path):
    if not password:
        raise ValueError("Missing password")
    expected = BasicAuth("chrome", password, encoding="utf-8").encode().encode("ascii")

    @web.middleware
    async def authenticate(request, handler):
        provided = request.headers.get("Authorization", "").encode("utf-8", "replace")
        if not hmac.compare_digest(expected, provided):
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

    # Only the bundled client and JS modules shipped by Debian are served.
    assets = {"/": web_root / "index.html",
              "/client.js": web_root / "client.js",
              "/style.css": web_root / "style.css"}
    for folder in ("core", "vendor"):
        for path in (novnc_root / folder).rglob("*.js"):
            assets["/" + path.relative_to(novnc_root).as_posix()] = path

    async def static(request):
        path = assets.get(request.path)
        if not path:
            raise web.HTTPNotFound()
        return web.FileResponse(path)

    async def screen(request):
        host = request.headers.get("Host")
        if not host or request.headers.getall("Origin", []) != [f"{request.scheme}://{host}"]:
            raise web.HTTPForbidden()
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

    app = web.Application(middlewares=[authenticate])
    app.on_response_prepare.append(headers)
    app.router.add_get("/ws", screen)
    app.router.add_get("/{asset:.*}", static)
    return app


def main():
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    password = (credentials / "password").read_text(encoding="utf-8").rstrip("\n")
    tls = None
    if os.environ["TLS"] == "yes":
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(credentials / "cert", credentials / "key")
    hosts = ["0.0.0.0"]
    if socket.has_ipv6 and Path("/proc/net/if_inet6").exists():
        hosts.append("::")
    web.run_app(create_app(password, SOCKET, WEB, NOVNC),
                host=hosts, port=int(os.environ["PORT"]), ssl_context=tls,
                shutdown_timeout=2, access_log=None, print=None)


if __name__ == "__main__":
    main()
