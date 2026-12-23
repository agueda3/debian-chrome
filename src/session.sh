#!/bin/bash
set -euo pipefail
umask 077

# The desktop and browsers share one private input-method bus. Only the
# desktop signals readiness, after X11 and the launchers are in place.
if [[ -z ${DBUS_SESSION_BUS_ADDRESS:-} ]]; then
    exec env -u NOTIFY_SOCKET DESKTOP_NOTIFY_SOCKET="$NOTIFY_SOCKET" \
        dbus-run-session -- /bin/bash "$0"
fi

# systemd provides a private /tmp and removes it when this service stops.
export HOME XDG_RUNTIME_DIR DISPLAY XAUTHORITY
HOME=$(mktemp -d /tmp/debian-chrome.XXXXXXXX)
XDG_RUNTIME_DIR="$HOME/runtime"
mkdir -m 700 "$XDG_RUNTIME_DIR"
mkdir -p /tmp/.X11-unix
DISPLAY=":$((100 + RANDOM % 800))"
XAUTHORITY=/run/debian-chrome/Xauthority
touch "$XAUTHORITY"
xauth -f "$XAUTHORITY" add "$DISPLAY" . "$(mcookie)"
printf '%s\n' "$DISPLAY" >/run/debian-chrome/display
chmod 0640 "$XAUTHORITY" /run/debian-chrome/display

sock=/run/debian-chrome/screen.sock
Xtigervnc "$DISPLAY" -auth "$XAUTHORITY" -nolisten tcp -noreset -s 0 \
    -geometry 1440x900 -depth 24 -desktop Debian-Chrome \
    -rfbport -1 -rfbunixpath "$sock" -rfbunixmode 0600 \
    -SecurityTypes None -AlwaysShared -MaxDisconnectionTime 600 \
    -AcceptCutText=1 -SendCutText=1 -SendPrimary=0 -SetPrimary=0 &
display_pid=$!
for ((i=0; i<200; i++)); do
    kill -0 "$display_pid"
    if [[ -S $sock ]] && xdpyinfo >/dev/null 2>&1; then break; fi
    sleep 0.1
done
xdpyinfo >/dev/null

# Only window management actions are bound. The desktop owns the launchers.
cat > "$HOME/rc.xml" <<'XML'
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <desktops><number>1</number></desktops>
  <theme>
    <name>/usr/local/lib/debian-chrome</name>
    <titleLayout>NLIMC</titleLayout>
    <!-- Openbox sizes the actual button hit boxes from the title font. -->
    <font place="ActiveWindow">
      <name>Noto Sans CJK SC</name><size>12</size><weight>Bold</weight>
    </font>
    <font place="InactiveWindow">
      <name>Noto Sans CJK SC</name><size>12</size><weight>Bold</weight>
    </font>
  </theme>
  <keyboard>
    <keybind key="W-d"><action name="ToggleShowDesktop"/></keybind>
    <keybind key="A-Tab"><action name="NextWindow"/></keybind>
    <keybind key="A-F4"><action name="Close"/></keybind>
  </keyboard>
  <mouse>
    <context name="Client">
      <mousebind button="Left" action="Press"><action name="Focus"/><action name="Raise"/></mousebind>
    </context>
    <context name="Titlebar">
      <mousebind button="Left" action="Press"><action name="Focus"/><action name="Raise"/></mousebind>
      <mousebind button="Left" action="Drag"><action name="Move"/></mousebind>
      <!-- After a viewport change the old position can put the buttons off screen.
           Constrain the restored frame to the current desktop without recentering it. -->
      <mousebind button="Left" action="DoubleClick">
        <action name="ToggleMaximize"/>
        <action name="MoveResizeTo"><monitor>all</monitor></action>
      </mousebind>
    </context>
    <context name="Close"><mousebind button="Left" action="Click"><action name="Close"/></mousebind></context>
    <context name="Iconify"><mousebind button="Left" action="Click"><action name="Iconify"/></mousebind></context>
    <context name="Maximize">
      <mousebind button="Left" action="Click">
        <action name="ToggleMaximize"/>
        <action name="MoveResizeTo"><monitor>all</monitor></action>
      </mousebind>
    </context>
    <context name="BottomLeft BottomRight Bottom Left Right Top TopLeft TopRight">
      <mousebind button="Left" action="Drag"><action name="Resize"/></mousebind>
    </context>
  </mouse>
  <applications>
    <application class="Chromium" type="normal"><decor>no</decor><maximized>yes</maximized></application>
    <application class="Google-chrome" type="normal"><decor>no</decor><maximized>yes</maximized></application>
  </applications>
</openbox_config>
XML
openbox --config-file "$HOME/rc.xml" &
wm_pid=$!

lib=/usr/local/lib/debian-chrome
# Mousepad uses a session-local keyfile. Only saved documents persist.
mkdir -p "$HOME/.config/glib-2.0/settings"
cat > "$HOME/.config/glib-2.0/settings/keyfile" <<'SETTINGS'
[org/xfce/mousepad/preferences/window]
path-in-title=false
toolbar-visible=true
SETTINGS
# shellcheck source=src/pinyin.sh
source "$lib/pinyin.sh"
# Keep the desktop usable with the web text editor if the IME fails to start.
start_pinyin desktop || export DCHROME_IME_UNAVAILABLE=1
tint2 -c "$lib/tint2rc" &
panel_pid=$!
NOTIFY_SOCKET="${DESKTOP_NOTIFY_SOCKET:-${NOTIFY_SOCKET:-}}" python3 -I "$lib/launcher.py" "$sock" &
desktop_pid=$!
wait -n "$desktop_pid" "$panel_pid" "$wm_pid" "$display_pid"
