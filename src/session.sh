#!/bin/bash
set -euo pipefail
umask 077

# systemd provides a private /tmp and removes it when this service stops.
export HOME XDG_RUNTIME_DIR DISPLAY XAUTHORITY
HOME=$(mktemp -d /tmp/debian-chrome.XXXXXXXX)
XDG_RUNTIME_DIR="$HOME/runtime"
mkdir -m 700 "$XDG_RUNTIME_DIR"
mkdir -p /tmp/.X11-unix
DISPLAY=":$((100 + RANDOM % 800))"
XAUTHORITY="$HOME/.Xauthority"
touch "$XAUTHORITY"
xauth -f "$XAUTHORITY" add "$DISPLAY" . "$(mcookie)"

sock=/run/debian-chrome/screen.sock
Xtigervnc "$DISPLAY" -auth "$XAUTHORITY" -nolisten tcp -noreset \
    -geometry 1440x900 -depth 24 -desktop Debian-Chrome \
    -rfbport -1 -rfbunixpath "$sock" -rfbunixmode 0660 \
    -SecurityTypes None -AlwaysShared -MaxDisconnectionTime 600 \
    -AcceptCutText=1 -SendCutText=1 -SendPrimary=0 -SetPrimary=0 &
display_pid=$!
for ((i=0; i<200; i++)); do
    kill -0 "$display_pid"
    if [[ -S $sock ]] && xdpyinfo >/dev/null 2>&1; then break; fi
    sleep 0.1
done
xdpyinfo >/dev/null
chmod 0660 "$sock"

# An empty Openbox menu prevents accidental desktop launches and shell shortcuts.
cat > "$HOME/rc.xml" <<'XML'
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <desktops><number>1</number></desktops>
  <applications>
    <application type="normal"><decor>no</decor><maximized>yes</maximized></application>
  </applications>
</openbox_config>
XML
openbox --config-file "$HOME/rc.xml" &
wm_pid=$!

case "$UA" in
    windows) platform="Windows NT 10.0; Win64; x64" ;;
    macos)   platform="Macintosh; Intel Mac OS X 10_15_7" ;;
    linux)   platform="X11; Linux x86_64" ;;
    native)  platform='' ;;
    *) exit 1 ;;
esac
ua_flags=()
if [[ -n $platform ]]; then
    version=$(chromium --version)
    [[ $version =~ ([0-9]+)\. ]]
    ua_flags=("--user-agent=Mozilla/5.0 ($platform) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${BASH_REMATCH[1]}.0.0.0 Safari/537.36")
fi

network=()
case "$WARP" in
    yes) network=(--proxy-server=socks5://127.0.0.1:40000 --disable-quic
                 --force-webrtc-ip-handling-policy=disable_non_proxied_udp
                 --dns-prefetch-disable) ;;
    no) network=(--no-proxy-server) ;;
    *) exit 1 ;;
esac

# Keep the session bus from notifying systemd before the browser window appears.
env -u NOTIFY_SOCKET dbus-run-session -- chromium --lang=zh-CN --ozone-platform=x11 \
    --user-data-dir="$HOME/profile" "${ua_flags[@]}" "${network[@]}" \
    --incognito --start-maximized --no-first-run --no-default-browser-check \
    --disable-sync --disable-background-networking --disable-search-engine-choice-screen \
    --disable-dev-shm-usage --disable-breakpad --disable-logging --password-store=basic &
browser_pid=$!

# Readiness means the browser has actually mapped a window, not just that X is up.
for ((i=0; i<360; i++)); do
    kill -0 "$browser_pid" "$wm_pid" "$display_pid"
    if grep -q '0x[1-9a-fA-F]' < <(xprop -root _NET_CLIENT_LIST); then
        systemd-notify --ready
        wait -n "$browser_pid" "$wm_pid" "$display_pid"
        exit 0
    fi
    sleep 0.25
done
echo 'Chromium 未能及时显示窗口。' >&2
exit 1
