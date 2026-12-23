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
grep -q '^IPAddressDeny=any' "$session"
grep -q 'warp.sh verify' "$session"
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
