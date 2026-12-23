#!/bin/bash
# Destructive integration test. Use only on an isolated, disposable Debian 13 VM.
# This replaces the password, temporarily enables HTTP and destroys the session.
set +x
set -euo pipefail
if [[ $# != 1 || $1 != --disposable-vm || $EUID != 0 ]]; then
    echo 'Run only on a disposable test VM: sudo bash tests/menu-smoke.sh --disposable-vm' >&2
    exit 2
fi

export PATH=/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin SHELL=/bin/bash LC_ALL=C.UTF-8
umask 077
cd /etc/debian-chrome
[[ -f managed && -s password && -s config && -s access-path && -x /usr/local/sbin/debian-chrome ]]
grep -qx 'VERSION_ID="13"' /etc/os-release

setting() { sed -n "s/^$1=//p" config; }
session_pid() { systemctl show --property=MainPID --value debian-chrome-session; }

# A PTY is required because password prompts read /dev/tty. Suppress all menu
# output, including the credentials it displays. The last 0 exits the main menu.
menu() {
    printf '%s\n' "$@" 0 |
        timeout -k 5s 210s script -q -E never -ec 'debian-chrome' /dev/null >/dev/null 2>&1
}

step='initial installation'
original_port=$(setting PORT)
original_host=$(setting HOST)
port=$original_port
original_ua=$(setting UA)
ua=$original_ua
original_path=$(<access-path)
expected_path=$original_path
tls=yes
expected_password=$(<password)
pid=$(session_pid)
[[ -n $original_host && $port =~ ^[1-9][0-9]{0,4}$ && -n $expected_password ]]

verify() {
    local current scheme=http
    [[ $(setting HOST) == "$original_host" && $(setting WARP) == no ]]
    [[ $(setting UA) == "$ua" && $(setting PORT) == "$port" && $(setting TLS) == "$tls" ]]
    [[ $(<password) == "$expected_password" && $(stat -c %a password) == 600 ]]
    [[ $(<access-path) == "$expected_path" && $(stat -c %a access-path) == 600 ]]
    systemctl is-active --quiet debian-chrome
    systemctl is-active --quiet debian-chrome-session
    systemctl is-active --quiet debian-chrome-terminal
    systemctl is-active --quiet debian-chrome-ssh.socket
    current=$(session_pid)
    [[ $current =~ ^[1-9][0-9]*$ ]]
    if [[ $1 == rebuilt ]]; then
        [[ $current != "$pid" ]]
    else
        [[ $current == "$pid" ]]
    fi
    pid=$current
    if [[ $tls == yes ]]; then scheme=https; fi
    # Pass the previous password and directory privately, outside argv and logs.
    python3 -I - "$scheme://127.0.0.1:$port/" 3<<<"${2:-}" 4<<<"${3:-}" 2>/dev/null <<'PY'
import asyncio
import os
from pathlib import Path
import sys

from aiohttp import BasicAuth, ClientSession, ClientTimeout
from yarl import URL

async def check():
    base = sys.argv[1]
    directory, = Path("access-path").read_text(encoding="ascii").splitlines()
    assert directory and "/" not in directory
    url = base + directory + "/"
    previous = os.fdopen(3, encoding="utf-8").read().rstrip("\n")
    old_dir = os.fdopen(4, encoding="utf-8").read().rstrip("\n")
    password = Path("password").read_text(encoding="utf-8").rstrip("\n")
    auth = BasicAuth("chrome", password, encoding="utf-8")
    async with ClientSession(timeout=ClientTimeout(total=8)) as client:
        blocked = [base]
        if old_dir:
            blocked.append(base + old_dir + "/")
        for target in blocked:
            for credential in (None, auth):
                async with client.get(target, auth=credential, ssl=False, allow_redirects=False) as response:
                    assert response.status == 403 and "WWW-Authenticate" not in response.headers
        for credential, expected in [(None, 401), (BasicAuth("chrome", previous, encoding="utf-8"), 401), (auth, 200)]:
            async with client.get(url, auth=credential, ssl=False, allow_redirects=False) as response:
                assert response.status == expected
                if expected == 401:
                    assert response.headers.get("WWW-Authenticate", "").startswith("Basic ")
        async with client.ws_connect(url + "ws", auth=auth, origin=str(URL(url).origin()), ssl=False) as ws:
            header = b""
            while len(header) < 12:
                header += await asyncio.wait_for(ws.receive_bytes(), 5)
            assert header.startswith(b"RFB 003.")

asyncio.run(check())
PY
    echo "PASS  $step"
}

restore_on_failure() {
    local rc=$?
    if ((rc == 0)); then return; fi
    echo "FAIL  $step. Attempting to restore HTTPS, port, UA and access path." >&2
    set +e
    if [[ $(setting TLS) == no ]]; then menu 4 y; fi
    if [[ $(<access-path) != "$original_path" ]]; then menu 15 "/$original_path/"; fi
    if [[ $(setting PORT) != "$original_port" ]]; then menu 2 "$original_port"; fi
    if [[ $(setting UA) != "$original_ua" ]]; then menu 1 "$original_ua" y; fi
    exit "$rc"
}

verify same
trap restore_on_failure EXIT
trap 'exit 130' INT TERM HUP

step='return from WARP submenu'
menu 5 0
verify same

step='cancel uninstall'
menu 11 ''
verify same

step='change port'
while read -r candidate; do
    if [[ $candidate != "$original_port" && $candidate != 40000 &&
          -z $(ss -H -ltn "sport = :$candidate") ]]; then
        port=$candidate
        break
    fi
done < <(shuf -i 12000-59999 -n 50)
[[ $port != "$original_port" ]]
menu 2 "$port"
verify same
[[ -z $(ss -H -ltn "sport = :$original_port") ]]

step='custom UTF-8 password'
previous=$expected_password
expected_password="菜单测试: $(openssl rand -hex 16)!"
menu 3 "$expected_password" "$expected_password"
verify same "$previous"

switch_ua() {
    local expected=same
    if [[ $ua != "$1" ]]; then expected=rebuilt; fi
    ua=$1
    menu 1 "$2" y
    verify "$expected"
}

step='macOS UA'
switch_ua macos 2

step='random password'
previous=$expected_password
menu 3 ''
expected_password=$(<password)
[[ $expected_password =~ ^[0-9a-f]{32}$ && $expected_password != "$previous" ]]
verify same "$previous"

# Avoid hitting systemd's start rate limit during rapid gateway restarts.
sleep 10
step='disable HTTPS'
tls=no
menu 4 y
verify same

step='restore HTTPS'
tls=yes
menu 4 y
verify same

step='Linux UA'
switch_ua linux 3

step='native browser UA via the independent desktop SSH worker'
DEBIAN_CHROME_SSH=1 switch_ua native 4
step='desktop input method'
nsenter -t "$(pgrep -u dchrome -xo Xtigervnc)" -m -e --setgid="$(id -g dchrome)" \
    --setuid="$(id -u dchrome)" -- fcitx5-remote --check >/dev/null
pgrep -xu dchrome fcitx5 >/dev/null
echo "PASS  $step"
step='desktop SSH uses the selected account, a PTY and the private socket'
ssh_dir=/run/debian-chrome-ssh
[[ -S $ssh_dir/console.sock && $(stat -c %U:%a "$ssh_dir/console.sock") == dchrome-term:600 ]]
[[ $(stat -c %U:%a "$ssh_dir/host") == root:600 && $(stat -c %U:%a "$ssh_dir/client") == dchrome-term:600 ]]
account=dchrome-term
if [[ -f terminal-root ]]; then account=root; fi
runuser -u dchrome-term -- ssh -F "$ssh_dir/ssh_config" -tt desktop-local \
    "test -t 0 && test \"\$(id -un)\" = $account && test \"\$PWD\" = \"\$HOME\" &&
     test \"\$DEBIAN_CHROME_SSH\" = 1 && [[ \$SSH_CONNECTION == *'$ssh_dir/console.sock'* ]]" </dev/null
echo "PASS  $step"
step='single click selects the first browser without opening it'
# Chrome is the first icon when both are enabled.
pointer=(nsenter -t "$(pgrep -u dchrome -xo Xtigervnc)" -m -e --setgid="$(id -g dchrome)"
    --setuid="$(id -u dchrome)" -- xdotool mousemove 72 54)
"${pointer[@]}" click 1
sleep 1
if pgrep -xu dchrome 'chrome|chromium' >/dev/null; then exit 1; fi
echo "PASS  $step"
step='double click opens the first browser with native UA'
"${pointer[@]}" click --repeat 2 --delay 100 1
python3 -I - <<'PY'
from pathlib import Path
import pwd
import time

uid = pwd.getpwnam("dchrome").pw_uid
desktop = Path("desktop.conf")
config = desktop.read_text(encoding="utf-8").splitlines() if desktop.exists() else []
private = not desktop.exists() or "CHROME_PERSIST=private" in config
executable = "chrome" if {"DESKTOP_BROWSER=chrome", "DESKTOP_BROWSER=both"}.intersection(config) else "chromium"
for _ in range(80):
    browsers = []
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if process.stat().st_uid == uid and (process / "exe").resolve().name == executable:
                args = (process / "cmdline").read_bytes().split(b"\0")
                if any(arg.startswith(b"--user-data-dir=") for arg in args) and not any(
                        arg.startswith(b"--type=") for arg in args):
                    browsers.append(args)
        except (FileNotFoundError, ProcessLookupError):
            pass
    if browsers:
        break
    time.sleep(0.5)
assert browsers
for args in browsers:
    assert (b"--incognito" in args) == private
    assert not any(arg.partition(b"=")[0] == b"--user-agent" for arg in args)
PY
echo "PASS  $step"

step='restore original port'
alternate_port=$port
port=$original_port
menu 2 "$port"
verify same
[[ -z $(ss -H -ltn "sport = :$alternate_port") ]]

step='Windows UA'
switch_ua windows 1
if [[ $ua != "$original_ua" ]]; then
    step='restore original UA'
    switch_ua "$original_ua" "$original_ua"
fi

step='custom access path'
expected_path="smoke$(openssl rand -hex 10)"
menu 15 "$expected_path"
verify same '' "$original_path"

step='random access path'
previous_path=$expected_path
menu 15 ''
expected_path=$(<access-path)
[[ $expected_path =~ ^[0-9a-f]{32}$ && $expected_path != "$original_path" && $expected_path != "$previous_path" ]]
verify same '' "$previous_path"

step='restore original access path'
previous_path=$expected_path
expected_path=$original_path
# Surround the value with slashes so a literal directory named "random" is restored.
menu 15 "/$original_path/"
verify same '' "$previous_path"

echo 'Menu smoke test passed. The VM now uses a new random password.'
