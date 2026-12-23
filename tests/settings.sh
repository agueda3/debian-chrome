#!/bin/bash
# Render units under a private temp directory without touching the installed services.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
source src/settings.sh
lib=$PWD/src
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cfg=$stage/config-dir
units=$stage/units
mkdir "$cfg" "$units"
gateway=$units/debian-chrome.service
session=$units/debian-chrome-session.service
load_desktop_config
[[ $browser == chromium && $chrome_persist == private && $telegram == no ]]
printf 'CHROME_PERSIST=yes\nTELEGRAM=yes\nTELEGRAM_PERSIST=no\n' > "$cfg/desktop.conf"
DESKTOP_BROWSER=chrome
load_desktop_config
[[ $browser == chromium && $chrome_persist == yes && $telegram == yes && $telegram_persist == no ]]
browser=both
save_desktop_config
browser=''
load_desktop_config
[[ $browser == both && $chrome_persist == yes && $telegram == yes && $telegram_persist == no ]]
normalize_path My_Test_1
save_access_path
[[ $(<"$cfg/access-path") == My_Test_1 && $(stat -c %a "$cfg/access-path") == 600 ]]

ua=windows port=443 tls=yes warp=yes host=127.0.0.1
access_password="测试! $(openssl rand -hex 8)"
original=$access_password
save_password
save_config
ensure_certificate
render_units
openssl x509 -in "$cfg/cert.pem" -noout -checkip "$host"
certificate=$(sha256sum "$cfg/cert.pem")
grep -q '^AmbientCapabilities=CAP_NET_BIND_SERVICE' "$gateway"
grep -q '^LoadCredential=key:' "$gateway"
grep -q '^LoadCredential=access-path:' "$gateway"
grep -q '^IPAddressDeny=any' "$session"
grep -Fxq 'StateDirectory=debian-chrome-browser' "$session"
grep -Fxq 'StateDirectory=debian-chrome-google' "$session"
grep -q 'warp.sh verify' "$lib/browser.sh"
grep -q '^User=dchrome-term' "$units/debian-chrome-terminal.service"
grep -Fxq 'StateDirectory=debian-chrome-terminal' "$units/debian-chrome-terminal.service"
grep -Fxq 'SocketMode=0600' "$units/debian-chrome-ssh.socket"
grep -Fxq 'ListenStream=/run/debian-chrome-ssh/console.sock' "$units/debian-chrome-ssh.socket"
grep -Fxq 'StopPropagatedFrom=debian-chrome-ssh.socket' "$units/debian-chrome-ssh@.service"
sudo_rule=$cfg/test-sudo
[[ $(terminal_mode) == no ]]
touch "$sudo_rule"
[[ $(terminal_mode) == yes ]]
touch "$cfg/terminal-root"
[[ $(terminal_mode) == root ]]
set_terminal_admin no
[[ $(terminal_mode) == no && ! -e $sudo_rule && ! -e $cfg/terminal-root ]]
grep -q '^WARP=yes$' "$cfg/config"

ua=macos port=12345 tls=no warp=no
save_config
render_units
if grep -Eq 'AmbientCapabilities|LoadCredential=(key|cert):' "$gateway"; then exit 1; fi
if grep -Eq '^PartOf=|^IPAddressDeny=|warp.sh verify|warp-svc.service' "$session"; then exit 1; fi
grep -q '^WARP=no$' "$cfg/config"
grep -q '^PORT=12345$' "$cfg/config"
grep -q '^UA=macos$' "$cfg/config"

tls=yes
ensure_certificate
render_units
[[ $(sha256sum "$cfg/cert.pem") == "$certificate" ]]
[[ $(<"$cfg/password") == "$original" && $(stat -c %a "$cfg/password") == 600 ]]
[[ $(grep -c '^LoadCredential=key:' "$gateway") == 1 ]]
access_password=''
save_password
[[ $(<"$cfg/password") =~ ^[a-f0-9]{32}$ ]]
echo 'Settings tests passed.'
