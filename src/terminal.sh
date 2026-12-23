#!/bin/bash
set -euo pipefail

# A local display number selects the X11 Unix socket across private /tmp mounts.
display_file=/run/debian-chrome/display
export XAUTHORITY=/run/debian-chrome/Xauthority
if [[ ! -f $display_file || -L $display_file || ! -f $XAUTHORITY || -L $XAUTHORITY ]] ||
    [[ $(stat -c %s "$display_file") != 5 ]] ||
    ! IFS= read -r -n 5 DISPLAY < "$display_file" ||
    [[ ! $DISPLAY =~ ^:[0-9]{3}$ ]]; then
    echo '终端无法读取有效的本地显示配置。' >&2
    exit 1
fi
export DISPLAY
export XMODIFIERS=@im=fcitx
export PS1='\u@\h:\w\$ '

fifo=/run/debian-chrome-terminal/open
mkfifo -m 0620 "$fifo"
# Close the FIFO before starting xterm. Only one window accepts input at a time.
while [[ -p $fifo && ! -L $fifo ]]; do
    if ! IFS= read -r -n 5 request < "$fifo" || [[ $request != open ]]; then
        continue
    fi
    /usr/bin/xterm -class DChromeTerminal -title 终端 -u8 -tn xterm-256color \
        -fa 'DejaVu Sans Mono' -fd 'Noto Sans Mono CJK SC' -fs 12 \
        -bg '#111827' -fg '#e5e7eb' -cr '#67e8f9' -b 12 -sl 5000 \
        -xrm '*utf8Title: true' -xrm '*color4: #60a5fa' \
        -xrm '*inputMethod: fcitx' -xrm '*preeditType: OverTheSpot,Root' \
        -xrm '*VT100.Translations: #override Ctrl <Key>v: insert-selection(CLIPBOARD)\nCtrl Shift <Key>c: copy-selection(CLIPBOARD)' \
        -e /bin/bash --noprofile --norc -i || :
done
