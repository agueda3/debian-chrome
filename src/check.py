"""Check login, client assets and the actual RFB connection before reporting success."""
import asyncio
from pathlib import Path
import sys

from aiohttp import BasicAuth, ClientSession, ClientTimeout
from yarl import URL


async def check(url, gateway_only=False):
    password = Path("/etc/debian-chrome/password").read_text(encoding="utf-8").rstrip("\n")
    auth = BasicAuth("chrome", password, encoding="utf-8")
    async with ClientSession(timeout=ClientTimeout(total=10)) as client:
        async with client.get(url, ssl=False) as response:
            if response.status != 401:
                raise RuntimeError("登录验证异常")
        for asset in ("", "client.js", "style.css", "core/rfb.js"):
            async with client.get(url + asset, auth=auth, ssl=False) as response:
                response.raise_for_status()
        if gateway_only:
            return
        async with client.ws_connect(url + "ws", origin=str(URL(url).origin()),
                                     auth=auth, ssl=False) as ws:
            data = b""
            while len(data) < 12:
                data += await asyncio.wait_for(ws.receive_bytes(), 6)
            if not data.startswith(b"RFB 003."):
                raise RuntimeError("未收到远程画面服务的协议头")


async def main():
    for attempt in range(15):
        try:
            await check(sys.argv[1], "--gateway" in sys.argv[2:])
            return
        except Exception:
            if attempt == 14:
                raise
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
