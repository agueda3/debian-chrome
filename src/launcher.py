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
BROWSERS = {
    "chromium": (profiles.BROWSER_STATE, "temporary-browser"),
    "chrome": (Path("/var/lib/debian-chrome-google"), "temporary-chrome"),
}
browsers = {}
browser_lock = threading.Lock()
resetting = threading.Event()


def activate(app):
    # Restrict the search to managed windows, including those minimized to the panel.
    clients = subprocess.check_output(["xprop", "-root", "_NET_CLIENT_LIST_STACKING"])
    name = {"chromium": b'"chromium"', "chrome": b'"google-chrome"',
            "terminal": b'"dchrometerminal"', "telegram": b'telegram'}[app]
    for xid in reversed(re.findall(rb"0x[0-9a-fA-F]+", clients)):
        info = subprocess.run(["xprop", "-id", xid, "WM_CLASS", "_NET_WM_WINDOW_TYPE", "_NET_WM_PID"],
                              stdout=subprocess.PIPE).stdout
        if name in info.lower() and (app not in BROWSERS or b"_NET_WM_WINDOW_TYPE_NORMAL" in info):
            if app in BROWSERS:
                pid = re.search(rb"_NET_WM_PID[^=]*= ([0-9]+)", info)
                try:
                    if not pid or Path(f"/proc/{int(pid[1])}").stat().st_uid != os.getuid():
                        continue
                except OSError:
                    continue
            return subprocess.call(["xdotool", "windowactivate", xid]) == 0
    return False


def launch(app):
    if resetting.is_set() or activate(app):
        return
    if app in BROWSERS:
        if browser_lock.acquire(blocking=False):
            try:
                browser = browsers.get(app)
                if browser is None or browser.poll() is not None:
                    browsers[app] = subprocess.Popen(["/bin/bash", LIB / "browser.sh", app],
                                                     start_new_session=True)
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
    if not browser_lock.acquire(blocking=False):
        return True
    try:
        exited = {app: child.returncode for app, child in browsers.items() if child.poll() is not None}
        for app in exited:
            del browsers[app]
    finally:
        browser_lock.release()
    for app, code in exited.items():
        if code == 42:
            desktop.warn("WARP 出口检查失败。请在管理菜单 5 中检查连接。")
        elif code:
            name = "Google Chrome" if app == "chrome" else "Chromium"
            desktop.warn(f"{name} 已退出。请点击桌面图标重新打开。")
    return True


def clear_browser(*apps):
    with browser_lock:
        for app in apps:
            state, temporary = BROWSERS[app]
            profiles.stop_group(browsers.get(app))
            browsers.pop(app, None)
            profiles.clear_contents(state)
            profiles.clear_contents(Path.home() / temporary)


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
                     args=(Path("/run/debian-chrome"), lambda: clear_browser("chromium"), restart_desktop),
                     kwargs={"chrome": lambda: clear_browser("chrome"),
                             "both": lambda: clear_browser(*BROWSERS)}).start()
    desktop.run(launch, ready, telegram=os.environ.get("TELEGRAM") == "yes",
                browser=os.environ.get("DESKTOP_BROWSER", "chromium"))
