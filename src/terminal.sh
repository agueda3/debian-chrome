#!/bin/bash
set -euo pipefail

if [[ ${1:-} == login ]]; then
    # sshd starts the account's own login shell, with a real PTY and PAM session.
    if /usr/bin/ssh -F /run/debian-chrome-ssh/ssh_config -tt desktop-local; then
        exit 0
    else
        status=$?
        if [[ $status == 255 ]]; then
            printf '\n本机 SSH 连接失败。请从独立 SSH 运行 debian-chrome logs 检查服务。\n按回车关闭。'
            read -r || :
        fi
        exit "$status"
    fi
fi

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
# This account has no access to the desktop user's private D-Bus. Use XIM.
export XMODIFIERS=@im=fcitx GTK_IM_MODULE=xim

fifo=/run/debian-chrome-terminal/open
mkfifo -m 0620 "$fifo"
# Close the FIFO before starting VTE. Only one window accepts input at a time.
while [[ -p $fifo && ! -L $fifo ]]; do
    if ! IFS= read -r -n 5 request < "$fifo" || [[ $request != open ]]; then
        continue
    fi
    # Seed the ordinary account as that user, never write a user-owned file as root.
    if [[ ! -e $HOME/.desktop-initialized ]]; then
        for file in .profile .bashrc .bash_logout; do
            if [[ -f /etc/skel/$file && ! -e $HOME/$file && ! -L $HOME/$file ]]; then
                cp -n "/etc/skel/$file" "$HOME/$file" || :
            fi
        done
        touch "$HOME/.desktop-initialized"
    fi
    /usr/bin/python3 -I /usr/local/lib/debian-chrome/terminal.py || :
done
