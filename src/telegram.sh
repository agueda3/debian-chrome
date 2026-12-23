#!/bin/bash
set -euo pipefail
umask 077

display_file=/run/debian-chrome/display
export XAUTHORITY=/run/debian-chrome/Xauthority
if [[ ! -f $display_file || -L $display_file || ! -f $XAUTHORITY || -L $XAUTHORITY ]] ||
    [[ $(stat -c %s "$display_file") != 5 ]] ||
    ! IFS= read -r -n 5 DISPLAY < "$display_file" ||
    [[ ! $DISPLAY =~ ^:[0-9]{3}$ ]]; then
    exit 1
fi
export DISPLAY

run=/run/debian-chrome-telegram
if [[ ${TELEGRAM_PERSIST:-yes} == yes ]]; then
    HOME=/var/lib/debian-chrome-telegram
else
    HOME=$run/temporary
    mkdir -m 0700 "$HOME"
fi
export HOME
export XDG_RUNTIME_DIR="$run/runtime" XDG_DATA_HOME="$run/data"
mkdir -m 0700 "$XDG_RUNTIME_DIR" "$XDG_DATA_HOME"

# Keep Telegram's startup logs in /run. Only tdata follows the selected profile.
workdir=$XDG_DATA_HOME/TelegramDesktop
mkdir -p "$workdir" "$HOME/tdata"
ln -sT "$HOME/tdata" "$workdir/tdata"
# Qt runs under a different UID and needs its own input-method bus.
# shellcheck source=src/pinyin.sh
source /usr/local/lib/debian-chrome/pinyin.sh
start_pinyin telegram || export QT_IM_MODULE=compose
client=(/usr/bin/telegram-desktop -workdir "$workdir")

shutdown() {
    trap - TERM
    if [[ -n ${first_client:-} ]] && kill -0 "$first_client" 2>/dev/null; then
        timeout -k 1 5 "${client[@]}" -quit 3>&- || :
    fi
    fcitx5-remote -e || :
    wait
    exit 0
}

fifo=$run/open
mkfifo -m 0620 "$fifo"
exec 3<> "$fifo"
trap shutdown TERM
while IFS= read -r -n 5 request <&3; do
    [[ $request == open ]] || continue
    # A second invocation asks the existing instance to show its tray window.
    # Allow at most the client and one activation request at a time.
    if [[ -n ${activation:-} ]] && kill -0 "$activation" 2>/dev/null; then continue; fi
    "${client[@]}" 3>&- &
    latest=$!
    if [[ -n ${first_client:-} ]] && kill -0 "$first_client" 2>/dev/null; then
        activation=$latest
    else
        first_client=$latest
    fi
done
