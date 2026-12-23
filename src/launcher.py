"""Launch the desktop applications without running a command shell as root."""
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import desktop
import profiles

SERVICES = {"terminal": "/run/debian-chrome-terminal/open",
            "telegram": "/run/debian-chrome-telegram/open"}
browser = None
browser_lock = threading.Lock()
resetting = threading.Event()


def activate(app):
    # Restrict the search to managed windows, including those minimized to the panel.
    clients = subprocess.check_output(["xprop", "-root", "_NET_CLIENT_LIST_STACKING"])
    name = {"browser": b'"chromium"', "terminal": b'"dchrometerminal"', "telegram": b'telegram'}[app]
    for xid in reversed(re.findall(rb"0x[0-9a-fA-F]+", clients)):
        info = subprocess.run(["xprop", "-id", xid, "WM_CLASS", "_NET_WM_WINDOW_TYPE", "_NET_WM_PID"],
                              stdout=subprocess.PIPE).stdout
        if name in info.lower() and (app != "browser" or b"_NET_WM_WINDOW_TYPE_NORMAL" in info):
            if app == "browser":
                pid = re.search(rb"_NET_WM_PID[^=]*= ([0-9]+)", info)
                try:
                    if not pid or Path(f"/proc/{int(pid[1])}").stat().st_uid != os.getuid():
                        continue
                except OSError:
                    continue
            return subprocess.call(["xdotool", "windowactivate", xid]) == 0
    return False


def launch(app):
    global browser
    if resetting.is_set() or activate(app):
        return
    if app == "browser":
        if browser_lock.acquire(blocking=False):
            try:
                if browser is None or browser.poll() is not None:
                    browser = subprocess.Popen(["/bin/bash", LIB / "browser.sh"], start_new_session=True)
            finally:
                browser_lock.release()
    elif app in SERVICES:
        try:
            fd = os.open(SERVICES[app], os.O_WRONLY | os.O_NONBLOCK)
            try:
                os.write(fd, b"open\n")
            finally:
                os.close(fd)
        except OSError:
            desktop.warn("应用暂未就绪，请稍后再试，或通过 SSH 检查应用服务。")


def check_browser():
    global browser
    if not browser_lock.acquire(blocking=False):
        return True
    try:
        if browser is None or browser.poll() is None:
            return True
        code = browser.returncode
        browser = None
    finally:
        browser_lock.release()
    if code == 42:
        desktop.warn("WARP 出口检查失败。请在管理菜单 5 中检查连接。")
    elif code:
        desktop.warn("浏览器已退出。请点击桌面图标重新打开。")
    return True


def clear_browser():
    global browser
    with browser_lock:
        profiles.stop_group(browser)
        browser = None
        profiles.clear_contents(profiles.BROWSER_STATE)
        profiles.clear_contents(Path.home() / "temporary-browser")


def restart_desktop():
    # The session supervisor watches this process. Allow the gateway to finish
    # the response before the desktop exits and systemd starts a fresh display.
    resetting.set()
    threading.Timer(1.5, os._exit, args=(0,)).start()


def ready():
    # Do not show the client an empty X display before the desktop has mapped.
    os.chmod(sys.argv[1], 0o660)
    subprocess.run(["systemd-notify", "--ready"], check=True)
    desktop.GLib.timeout_add_seconds(1, check_browser)
    if os.environ.get("DCHROME_IME_UNAVAILABLE"):
        desktop.warn("中文输入法未能启动。可使用左侧「输入文字」，或保存工作后重启桌面。")


if __name__ == "__main__":
    threading.Thread(target=profiles.serve, daemon=True,
                     args=(Path("/run/debian-chrome"), clear_browser, restart_desktop)).start()
    desktop.run(launch, ready, telegram=os.environ.get("TELEGRAM") == "yes")
