#!/bin/bash
# Sourced by the installer, under its lock. No writes to /etc/debian-chrome.
declare -g cfg lib bin units stage work switching
# This file is sourced inside main. The EXIT trap runs after its locals unwind.
declare -ga active=()
switching=no

# Build a complete new tree and render systemd units with the existing options.
stage_program() {
    lib="$work/new" bin="$work/debian-chrome" install_files
    lib="$work/new" units="$work" stage="$work" render_units
}

program_matches() {
    cmp -s "$work/debian-chrome" "$bin" &&
        cmp -s "$work/debian-chrome.service" "$units/debian-chrome.service" &&
        cmp -s "$work/debian-chrome-session.service" "$units/debian-chrome-session.service" &&
        diff -qr --exclude=__pycache__ "$work/new" "$lib" >/dev/null
}

finish_update() {
    local rc=$? restored=yes
    trap - EXIT
    trap '' HUP INT TERM
    set +e
    if [[ $switching == yes ]]; then
        echo '更新未完成，正在恢复旧程序和服务。' >&2
        if [[ -d $work/old/lib ]]; then
            systemctl stop debian-chrome.service debian-chrome-session.service || restored=no
            if [[ -e $lib ]]; then mv -T "$lib" "$work/failed" || restored=no; fi
            mv -T "$work/old/lib" "$lib" || restored=no
            cp -p "$work/old/debian-chrome" "$bin" || restored=no
            cp -p "$work/old/"*.service "$units/" || restored=no
            systemctl daemon-reload || restored=no
        fi
        if ((${#active[@]})); then
            systemctl reset-failed "${active[@]}" 2>/dev/null
            systemctl start "${active[@]}" || restored=no
        fi
        if [[ $restored == yes ]]; then
            echo '已恢复旧程序，配置和密码未变。' >&2
        fi
    fi
    if [[ $restored == yes ]]; then
        rm -rf -- "$work"
    else
        printf '恢复时发生错误，请检查 debian-chrome status 和 %s 中的备份。\n' "$work" >&2
    fi
    rm -rf -- "$stage"
    exit "$rc"
}

update_installation() {
    local scheme=http unit state
    # shellcheck source=/dev/null
    source "$cfg/config"
    port=${PORT:-} tls=${TLS:-} warp=${WARP:-}
    [[ ${UA:-} =~ ^(windows|macos|linux|native)$ && -n ${HOST:-} &&
        $port =~ ^[1-9][0-9]{0,4}$ && $port -le 65535 &&
        $tls =~ ^(yes|no)$ && $warp =~ ^(yes|no)$ ]] || fail '现有配置不完整，已取消更新。'
    if [[ $tls == yes ]]; then
        [[ -s $cfg/cert.pem && -s $cfg/key.pem ]] || fail '证书或密钥缺失，已取消更新。'
        scheme=https
    fi
    # Keep the replacement and old program on the same filesystem for renames.
    umask 077
    work=$(mktemp -d "$lib.update.XXXXXXXX")
    trap finish_update EXIT
    trap 'exit 130' HUP INT TERM
    stage_program
    if program_matches; then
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
    mkdir "$work/old"
    cp -p "$bin" "$units"/debian-chrome{,-session}.service "$work/old/"
    echo '正在更新程序，保留现有配置、密码和证书…'
    switching=yes
    systemctl stop debian-chrome.service debian-chrome-session.service
    mv -T "$lib" "$work/old/lib"
    mv -T "$work/new" "$lib"
    install -m 755 "$work/debian-chrome" "$bin"
    install -m 644 "$work"/debian-chrome{,-session}.service "$units/"
    systemctl daemon-reload
    if ((${#active[@]})); then
        systemctl start "${active[@]}"
        systemctl is-active -q debian-chrome-session.service
        if [[ ${active[0]} == debian-chrome.service ]]; then
            python3 -I "$lib/check.py" "$scheme://127.0.0.1:$port/"
        fi
    fi
    switching=no
    echo '更新完成。配置、密码和证书已保留。'
}
