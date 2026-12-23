"""Check login, client assets and the actual RFB connection before reporting success."""
import asyncio
from pathlib import Path
import re
import sys

from aiohttp import BasicAuth, ClientSession, ClientTimeout
from yarl import URL

CONFIG = Path("/etc/debian-chrome")


async def check(url, gateway_only=False):
    access_path = (CONFIG / "access-path").read_text(encoding="ascii").removesuffix("\n")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", access_path):
        raise RuntimeError("访问目录配置无效")
    base = url + access_path + "/"
    password = (CONFIG / "password").read_text(encoding="utf-8").rstrip("\n")
    auth = BasicAuth("chrome", password, encoding="utf-8")
    async with ClientSession(timeout=ClientTimeout(total=10)) as client:
        async with client.get(url, ssl=False, allow_redirects=False) as response:
            if response.status != 403 or "WWW-Authenticate" in response.headers:
                raise RuntimeError("根路径访问限制异常")
        async with client.get(base, ssl=False, allow_redirects=False) as response:
            if response.status != 401 or not response.headers.get("WWW-Authenticate", "").startswith("Basic "):
                raise RuntimeError("登录验证异常")
        for asset in ("", "client.js", "style.css", "core/rfb.js"):
            async with client.get(base + asset, auth=auth, ssl=False, allow_redirects=False) as response:
                if response.status != 200:
                    raise RuntimeError("远程桌面资源检查失败")
        if gateway_only:
            return
        async with client.ws_connect(base + "ws", origin=str(URL(url).origin()),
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
                # Client errors can include the private access URL.
                raise SystemExit("连接检查失败，请检查网页入口和桌面服务。") from None
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
