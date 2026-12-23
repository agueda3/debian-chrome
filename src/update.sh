#!/bin/bash
# Sourced under the install lock. Only add an access path when migrating old installs.
declare -g cfg lib bin units stage work switching documents google_state browser
declare -g terminal_home terminal_migration
# This file is sourced inside main. The EXIT trap runs after its locals unwind.
declare -ga active=()
switching=no
added_terminal=no
added_telegram=no
added_path=no
added_documents=no
added_google=no
added_terminal_home=no

# Build a complete new tree and render systemd units with the existing options.
stage_program() {
    lib="$work/new" bin="$work/debian-chrome" install_files
    lib="$work/new" units="$work" stage="$work" render_units
}

program_matches() {
    cmp -s "$work/debian-chrome" "$bin" &&
        cmp -s "$work/debian-chrome.service" "$units/debian-chrome.service" &&
        cmp -s "$work/debian-chrome-session.service" "$units/debian-chrome-session.service" &&
        cmp -s "$work/debian-chrome-terminal.service" "$units/debian-chrome-terminal.service" &&
        cmp -s "$work/debian-chrome-ssh.socket" "$units/debian-chrome-ssh.socket" &&
        cmp -s "$work/debian-chrome-ssh@.service" "$units/debian-chrome-ssh@.service" &&
        cmp -s "$work/debian-chrome-telegram.service" "$units/debian-chrome-telegram.service" &&
        diff -qr --exclude=__pycache__ --exclude=locale "$work/new" "$lib" >/dev/null
}

finish_update() {
    local rc=$? restored=yes
    trap - EXIT
    trap '' HUP INT TERM
    set +e
    if [[ $switching == yes ]]; then
        echo '更新未完成，正在恢复旧程序和服务。' >&2
        if [[ $added_path == yes ]]; then rm -f "$cfg/access-path" "$cfg/access-path.new" || restored=no; fi
        if [[ -d $work/old/lib ]]; then
            systemctl stop debian-chrome.service debian-chrome-session.service || restored=no
            if [[ -e $lib ]]; then mv -T "$lib" "$work/failed" || restored=no; fi
            mv -T "$work/old/lib" "$lib" || restored=no
            cp -p "$work/old/debian-chrome" "$bin" || restored=no
            cp -p "$work/old/"*.service "$units/" || restored=no
            if [[ -f $work/old/debian-chrome-ssh.socket ]]; then
                cp -p "$work/old/debian-chrome-ssh.socket" "$units/" || restored=no
            else
                rm -f "$units/debian-chrome-ssh.socket" || restored=no
            fi
            if [[ ! -f $work/old/debian-chrome-ssh@.service ]]; then
                rm -f "$units/debian-chrome-ssh@.service" || restored=no
            fi
            if [[ $added_terminal == yes ]]; then
                rm -f "$units/debian-chrome-terminal.service" || restored=no
                remove_empty_state /var/lib/debian-chrome-browser
            fi
            if [[ $added_telegram == yes ]]; then
                rm -f "$units/debian-chrome-telegram.service" || restored=no
                remove_empty_state /var/lib/debian-chrome-telegram
            fi
            if [[ $added_documents == yes ]]; then remove_empty_state "$documents"; fi
            if [[ $added_google == yes ]]; then remove_empty_state "$google_state"; fi
            if [[ $added_terminal_home == yes ]]; then remove_empty_state "$terminal_home"; fi
            systemctl daemon-reload || restored=no
        fi
        if [[ $terminal_migration == migrated ]]; then
            usermod -d /run/debian-chrome-terminal dchrome-term || restored=no
        fi
        if ((${#active[@]})); then
            systemctl reset-failed "${active[@]}" 2>/dev/null
            systemctl start "${active[@]}" || restored=no
        fi
        if [[ $restored == yes ]]; then
            echo '已恢复旧程序，配置和密码未变。' >&2
        fi
        if [[ $added_terminal == yes ]]; then userdel dchrome-term || restored=no; fi
        if [[ $added_telegram == yes ]]; then userdel dchrome-tg || restored=no; fi
    fi
    if [[ $restored == yes ]]; then
        rm -rf -- "$work"
    else
        printf '恢复时发生错误，请检查 debian-chrome status 和 %s 中的备份。\n' "$work" >&2
    fi
    rm -rf -- "$stage"
    exit "$rc"
}

remove_empty_state() {
    # The preflight rejected any existing directory. Never remove user files.
    if [[ -d $1 ]] && ! rmdir "$1"; then
        printf '已保留非空资料目录，请在重试前检查 %s。\n' "$1" >&2
    fi
}

update_installation() {
    local scheme=http unit state
    # shellcheck source=/dev/null
    source "$cfg/config"
    load_desktop_config
    if [[ -f $cfg/access-path ]]; then
        access_path=$(<"$cfg/access-path")
        valid_access_path "$access_path" || fail '原访问目录无效，已取消更新。'
    fi
    port=${PORT:-} tls=${TLS:-} warp=${WARP:-}
    [[ ${UA:-} =~ ^(windows|macos|linux|native)$ && -n ${HOST:-} &&
        $port =~ ^[1-9][0-9]{0,4}$ && $port -le 65535 &&
        $tls =~ ^(yes|no)$ && $warp =~ ^(yes|no)$ ]] || fail '现有配置不完整，已取消更新。'
    if [[ $tls == yes ]]; then
        [[ -s $cfg/cert.pem && -s $cfg/key.pem ]] || fail '证书或密钥缺失，已取消更新。'
        scheme=https
    fi
    check_state_directories
    check_terminal_account
    # Keep the replacement and old program on the same filesystem for renames.
    umask 077
    work=$(mktemp -d "$lib.update.XXXXXXXX")
    trap finish_update EXIT
    trap 'exit 130' HUP INT TERM
    stage_program
    if [[ -f $cfg/access-path && $terminal_migration == none ]] && program_matches; then
        echo '当前已是最新版本，无需重启。'
        return
    fi
    for unit in debian-chrome.service debian-chrome-session.service; do
        state=$(systemctl show --property=ActiveState --value "$unit")
        case "$state" in
            active) active+=("$unit") ;;
            inactive|failed) ;;
            *) fail '服务状态正在变化或无法读取，请稍后重试。' ;;
        esac
    done
    if [[ ${active[0]:-} == debian-chrome.service && ${#active[@]} == 1 ]]; then
        fail '网页入口仍在运行，但浏览器未就绪。请稍后重试，或先停止服务再更新。'
    fi
    WARP="$warp" python3 -I "$stage/guard.py" check
    install_desktop_dependencies
    ensure_browsers "$browser"
    lib="$work/new" install_editor_locale
    mkdir "$work/old"
    cp -p "$bin" "$units"/debian-chrome{,-session}.service "$work/old/"
    for unit in debian-chrome-ssh.socket debian-chrome-ssh@.service; do
        if [[ -f $units/$unit ]]; then cp -p "$units/$unit" "$work/old/"; fi
    done
    if [[ -f $units/debian-chrome-terminal.service ]]; then
        cp -p "$units/debian-chrome-terminal.service" "$work/old/"
    fi
    if [[ -f $units/debian-chrome-telegram.service ]]; then
        cp -p "$units/debian-chrome-telegram.service" "$work/old/"
    fi
    echo '正在更新程序，保留现有配置、密码和证书…'
    switching=yes
    if [[ ! -f $cfg/access-path ]]; then
        added_path=yes
        normalize_path random
        save_access_path
    fi
    if [[ ! -f $work/old/debian-chrome-terminal.service ]]; then
        create_terminal_account
        added_terminal=yes
    fi
    if [[ ! -f $work/old/debian-chrome-telegram.service ]]; then
        create_telegram_account
        added_telegram=yes
    fi
    systemctl stop debian-chrome.service debian-chrome-session.service
    migrate_terminal_home
    mv -T "$lib" "$work/old/lib"
    mv -T "$work/new" "$lib"
    install -m 755 "$work/debian-chrome" "$bin"
    install -m 644 "$work"/debian-chrome{,-session,-terminal,-telegram}.service "$units/"
    install -m 644 "$work"/debian-chrome-ssh{.socket,@.service} "$units/"
    systemctl daemon-reload
    if ((${#active[@]})); then
        if [[ ! -e $documents && ! -L $documents ]]; then added_documents=yes; fi
        if [[ ! -e $google_state && ! -L $google_state ]]; then added_google=yes; fi
        if [[ ! -e $terminal_home && ! -L $terminal_home ]]; then added_terminal_home=yes; fi
        systemctl start "${active[@]}"
        systemctl is-active -q debian-chrome-session.service
        terminal_ready
        if [[ ${active[0]} == debian-chrome.service ]]; then
            python3 -I "$lib/check.py" "$scheme://127.0.0.1:$port/"
        fi
    fi
    switching=no
    echo '更新完成。配置、密码和证书已保留。'
    if [[ $added_path == yes ]]; then
        local address=$HOST
        if [[ $address == *:* ]]; then address="[$address]"; fi
        printf '首次启用访问目录，原根地址现返回 403。请使用新地址  %s://%s:%s/%s/\n' \
            "$scheme" "$address" "$port" "$access_path"
    fi
}
