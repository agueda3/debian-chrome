"""Clear only one application's own data as its unprivileged service user."""
import os
from pathlib import Path
import pwd
import shutil
import signal
import socket
import struct
import subprocess
import time

LIB = Path(__file__).resolve().parent
TELEGRAM_RUN = Path("/run/debian-chrome-telegram")
TELEGRAM_STATE = Path("/var/lib/debian-chrome-telegram")
BROWSER_STATE = Path("/var/lib/debian-chrome-browser")


def clear_contents(folder):
    # Do not follow application-created links, including links in the profile.
    if folder.is_symlink() or not shutil.rmtree.avoids_symlink_attacks:
        raise OSError("Unsafe profile root")
    if not folder.exists():
        return
    for entry in folder.iterdir():
        if not entry.is_symlink() and entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def stop_group(child, graceful=False):
    if child is None or child.poll() is not None:
        return
    # Each app has a separate process group. Never signal the desktop or terminal.
    try:
        if graceful:
            child.terminate()
        else:
            os.killpg(child.pid, signal.SIGTERM)
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            pass
        # The launcher may have exited before the actual application.
        for _ in range(20):
            os.killpg(child.pid, 0)
            time.sleep(0.1)
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait(timeout=3)


def serve(directory, clear, reset=None, *, chrome=None, both=None):
    """Only allow local cleanup and optional desktop restart. No filenames or shell input."""
    callbacks = {b"clear\n": clear, b"chrome\n": chrome, b"both\n": both}
    if reset is not None:
        # A legacy single-browser service has no separate Chrome profile.
        callbacks[b"reset\n"] = clear if chrome is None and both is None else both
    gateway = pwd.getpwnam("dchrome-web").pw_uid
    path = directory / "clear.sock"
    path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(path))
        path.chmod(0o660)
        server.listen(4)
        while True:
            client, _ = server.accept()
            with client:
                client.settimeout(3)
                try:
                    _, uid, _ = struct.unpack("3i", client.getsockopt(
                        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
                    if uid != gateway:
                        continue
                    with client.makefile("rb") as stream:
                        command = stream.readline(7)
                    cleanup = callbacks.get(command)
                    if cleanup is None:
                        continue
                    cleanup()
                    client.sendall(b"ok\n")
                    if command == b"reset\n":
                        reset()
                except (OSError, subprocess.SubprocessError):
                    # A failed or interrupted request must not imply success.
                    continue


def telegram():
    enabled = os.environ.get("TELEGRAM") == "yes"
    child = None

    def start():
        nonlocal child
        if not enabled:
            return
        child = subprocess.Popen(["/bin/bash", LIB / "telegram.sh"], start_new_session=True)
        # The launcher initializes a private input method before opening its FIFO.
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if child.poll() is not None:
                break
            if (TELEGRAM_RUN / "open").is_fifo():
                return
            time.sleep(0.05)
        raise OSError("Telegram launcher unavailable")

    def clear():
        stop_group(child, graceful=True)
        # The FIFO and the private run directory belong to this service only.
        (TELEGRAM_RUN / "open").unlink(missing_ok=True)
        for name in ("runtime", "data", "temporary"):
            location = TELEGRAM_RUN / name
            if location.is_symlink():
                location.unlink()
            elif location.exists():
                shutil.rmtree(location)
        clear_contents(TELEGRAM_STATE)
        start()

    def shutdown(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, shutdown)
    try:
        start()
        serve(TELEGRAM_RUN, clear)
    finally:
        stop_group(child, graceful=True)


if __name__ == "__main__":
    telegram()
