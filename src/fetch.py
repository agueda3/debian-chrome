"""Fetch a verified installer into a private staging directory. Never run it."""
import base64
from contextlib import closing
import hashlib
from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import sys
import tempfile


API_PATH = "/repos/agueda3/debian-chrome/contents/install.sh?ref=main"
MAX_FILE = 1024 * 1024
MAX_RESPONSE = 2 * MAX_FILE
HEADER = (
    "#!/bin/bash\n"
    "# debian-chrome · https://github.com/agueda3/debian-chrome\n"
    "# debian-chrome-update: 1\n"
).encode("utf-8")


def download():
    # HTTPSConnection verifies the peer and never follows redirects or download_url.
    with closing(HTTPSConnection("api.github.com", timeout=15)) as client:
        client.request("GET", API_PATH, headers={
            "User-Agent": "debian-chrome-updater",
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
        })
        with client.getresponse() as response:
            if response.status in (403, 429):
                raise SystemExit("GitHub 暂时限制访问，请稍后再试。")
            if response.status != 200:
                raise SystemExit("无法从 GitHub 获取更新，请检查仓库和网络。")
            raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise SystemExit("GitHub 响应过大，已取消更新。")
    return raw


def verify(raw):
    item = json.loads(raw.decode("utf-8"))
    if (not isinstance(item, dict) or item.get("type") != "file"
            or item.get("path") != "install.sh" or item.get("encoding") != "base64"
            or type(item.get("size")) is not int or not 0 < item["size"] <= MAX_FILE
            or not isinstance(item.get("content"), str)):
        raise ValueError

    # GitHub wraps Base64 at line breaks. Reject other whitespace and bad padding.
    encoded = item["content"].replace("\n", "").encode("ascii")
    data = base64.b64decode(encoded, validate=True)
    if len(data) != item["size"] or base64.b64encode(data) != encoded:
        raise ValueError

    # Git object identity checks integrity, not the publisher's signature.
    blob = f"blob {len(data)}\0".encode("ascii") + data
    if hashlib.sha1(blob, usedforsecurity=False).hexdigest() != item.get("sha"):
        raise ValueError
    if (not data.startswith(HEADER) or b"\n  sudo bash install.sh --update " not in data
            or b"\0" in data):
        raise SystemExit("下载的文件不是支持 --update 的 debian-chrome 安装脚本。")
    return data


def main(args):
    if len(args) != 1 or not Path(args[0]).is_absolute():
        raise SystemExit("请指定临时目录中安装脚本的绝对路径。")
    output = Path(args[0])
    try:
        data = verify(download())
    except (HTTPException, OSError):
        raise SystemExit("下载更新失败，请检查网络连接和系统证书。") from None
    except (ValueError, RecursionError):
        raise SystemExit("GitHub 响应格式或文件完整性校验失败，已取消更新。") from None

    # Publish the complete file atomically without replacing an existing path.
    try:
        tmp = tempfile.NamedTemporaryFile(dir=output.parent, delete=False)
        try:
            with tmp:
                tmp.write(data)
            os.link(tmp.name, output)
        finally:
            os.unlink(tmp.name)
    except OSError:
        raise SystemExit("无法保存更新文件，请检查临时目录和磁盘空间。") from None


if __name__ == "__main__":
    main(sys.argv[1:])
