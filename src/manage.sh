#!/bin/bash
set -euo pipefail
set +x
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C.UTF-8
[[ $EUID == 0 ]] || { echo '请使用 sudo debian-chrome 运行。' >&2; exit 1; }
cfg=/etc/debian-chrome
lib=/usr/local/lib/debian-chrome
bin=/usr/local/sbin/debian-chrome
units=/etc/systemd/system
service=debian-chrome
session=debian-chrome-session
defaults=no
unset access_password
access_password=''
cd "$cfg"
# shellcheck source=src/settings.sh
source "$lib/settings.sh"

fail() { printf '错误：%s\n' "$*" >&2; exit 1; }

load_config() {
    # shellcheck source=/dev/null
    source ./config
    ua=${UA:?} port=${PORT:?} old_port=${PORT:?} tls=${TLS:?} warp=${WARP:?} host=${HOST:?}
    scheme=http
    if [[ $tls == yes ]]; then scheme=https; fi
    local address=$host
    if [[ $address == *:* ]]; then address="[$address]"; fi
    url="$scheme://$address:$port/"
}

show_endpoint() {
    printf '\n地址  %s\n' "$url"
    if [[ $tls == yes ]]; then
        echo '请先核对自签名证书指纹，再输入密码。'
        openssl x509 -in cert.pem -noout -sha256 -fingerprint
    else
        echo '警告！HTTP 将明文传输密码、键盘输入和画面，仅适用于受信网络。'
    fi
    printf '请在云安全组和防火墙中仅向自己的 IP 放行 TCP %s。\n' "$port"
    echo '如 VPS 使用 NAT，请将地址中的内网 IP 换成公网 IP，并检查端口映射。'
}

show_info() {
    show_endpoint
    printf '账号  chrome\n密码  %s\nUA    %s\nWARP  %s\n' "$(<password)" "$ua" "$warp"
}

confirm() {
    local answer
    read -rp "$1 [y/N]：" answer || exit 0
    case ${answer,,} in
        y|yes) ;;
        *) echo '已取消。'; exit 0 ;;
    esac
}

state_label() {
    case "$1" in
        active) echo '运行中' ;;
        inactive) echo '已停止' ;;
        activating) echo '启动中' ;;
        deactivating) echo '停止中' ;;
        failed) echo '启动失败' ;;
        *) echo "$1" ;;
    esac
}

menu() {
    local choice cmd web_state browser_state platform ssl_label warp_label
    while :; do
        load_config
        web_state=$(systemctl is-active "$service" || :)
        browser_state=$(systemctl is-active "$session" || :)
        printf '\n── Debian Chrome 管理菜单 ──\n%s\n' "$url"
        case "$ua" in
            windows) platform=Windows ;;
            macos) platform=macOS ;;
            linux) platform=Linux ;;
            native) platform='原生 Chromium' ;;
            *) platform=$ua ;;
        esac
        ssl_label=关闭 warp_label=关闭
        if [[ $tls == yes ]]; then ssl_label=开启; fi
        if [[ $warp == yes ]]; then warp_label=开启; fi
        printf '网页入口 %s    浏览器 %s\n\n' "$(state_label "$web_state")" "$(state_label "$browser_state")"
        printf '  1  修改浏览器 UA    [%s]\n' "$platform"
        printf '  2  修改访问端口     [%s]\n' "$port"
        printf '  3  修改访问密码\n'
        printf '  4  切换 SSL / HTTPS [%s]\n' "$ssl_label"
        printf '  5  管理 WARP        [%s]\n' "$warp_label"
        printf '  6  查看地址和密码\n  7  查看服务状态\n'
        if [[ $web_state == active ]]; then
            echo '  8  停止服务'
        else
            echo '  8  启动服务'
        fi
        printf '  9  重启并清空浏览会话\n 10  一键更新（GitHub，保留配置和密码，有更新时清空会话）\n 11  一键卸载\n  0  退出\n\n'
        read -rp '请选择 [0-11]：' choice || return 0
        case "$choice" in
            1) cmd=ua ;;
            2) cmd=port ;;
            3) cmd=password ;;
            4) cmd=ssl ;;
            5) cmd=warp ;;
            6) cmd=info ;;
            7) cmd=status ;;
            8) if [[ $web_state == active ]]; then cmd=stop; else cmd=start; fi ;;
            9) cmd=restart ;;
            10)
                if "$bin" update; then exec "$bin" menu; fi
                continue ;;
            11)
                if "$bin" uninstall; then return 0; fi
                continue ;;
            0|q|Q) return 0 ;;
            *) echo '请输入 0 到 11。'; continue ;;
        esac
        # Run one action per process so cancellation or a failed change returns here.
        if [[ $cmd == stop || $cmd == restart ]]; then
            read -rp '当前标签页和临时数据会被清空，继续吗？[y/N]：' choice || return 0
            [[ ${choice,,} == y || ${choice,,} == yes ]] || continue
        fi
        "$bin" "$cmd" || :
    done
}

select_change() {
    local reply
    case "$1" in
        ua)
            read -rp '1 Windows  2 macOS  3 Linux  4 原生 Chromium（不覆盖 UA）  0 返回：' reply || exit 0
            case ${reply,,} in
                1|windows) ua=windows ;;
                2|macos) ua=macos ;;
                3|linux) ua=linux ;;
                4|native) ua=native ;;
                ''|0) exit 0 ;;
                *) fail '无效的 UA 选项。' ;;
            esac
            [[ $ua != "$UA" ]] || { echo 'UA 未改变。'; exit 0; }
            confirm '修改 UA 会重建浏览器并清空当前标签页，继续吗？' ;;
        port)
            read -rp '输入新端口 [回车随机，0 返回]：' port || exit 0
            case "$port" in
                0) exit 0 ;;
                ''|random) port=$(random_port) ;;
            esac
            [[ $port != "$old_port" ]] || { echo '端口未改变。'; exit 0; }
            valid_port "$port" || fail '端口无效、受浏览器限制或已被占用。'
            [[ $warp != yes || $port != 40000 ]] || fail '40000 已预留给 WARP。' ;;
        password) choose_password ;;
        reset-password) ;; # Empty input requests a new random password.
        ssl)
            if [[ $tls == yes ]]; then
                confirm '关闭 HTTPS 后密码和画面将以明文传输，确认关闭吗？'
                tls=no
            else
                confirm '启用 HTTPS 并使用自签名证书吗？'
                tls=yes
            fi ;;
        warp)
            read -rp '1 开启或重试 WARP  2 关闭 WARP  3 检查出口  0 返回：' reply || exit 0
            case "$reply" in
                1)
                    [[ $port != 40000 ]] || fail '请先将网页访问端口从 40000 改为其他端口。'
                    echo '首次启用会安装 Cloudflare 客户端。验证失败将保持浏览器断网，需手动重试或关闭 WARP。'
                    echo 'Cloudflare 服务条款 https://www.cloudflare.com/application/terms/'
                    confirm '同意条款并重建浏览器吗？当前标签页会清空。'
                    warp=yes ;;
                2)
                    [[ $warp == yes ]] || { echo 'WARP 已关闭。'; exit 0; }
                    confirm '关闭 WARP 将改用 VPS 直连并清空当前标签页，继续吗？'
                    warp=no ;;
                3) warp_status; exit 0 ;;
                ''|0) exit 0 ;;
                *) fail '无效的 WARP 选项。' ;;
            esac ;;
    esac
}

warp_status() {
    if [[ $warp == yes ]]; then bash "$lib/warp.sh" status
    else echo '浏览器未配置 WARP。'; fi
}

# A gateway change is reversible. Keep a private snapshot only during the switch.
restore_on_exit() {
    local rc=$?
    trap - EXIT
    set +e
    if [[ $rollback == yes ]]; then
        echo '变更失败，正在恢复原设置。' >&2
        local restored=yes
        cp -p "$stage/old"/{config,password} "$cfg/" || restored=no
        cp -p "$stage/old/"*.service "$units/" || restored=no
        if [[ -s $stage/old/cert.pem && -s $stage/old/key.pem ]]; then
            cp -p "$stage/old/"*.pem "$cfg/" || restored=no
        fi
        systemctl daemon-reload || restored=no
        if [[ $running == yes ]]; then
            systemctl reset-failed "$target" 2>/dev/null
            systemctl restart "$target" || restored=no
        fi
        if [[ $restored != yes ]]; then echo '恢复时发生错误，请检查 debian-chrome status。' >&2; fi
    fi
    rm -f "$cfg/config.new" "$cfg/password.new"
    rm -rf -- "$stage"
    exit "$rc"
}

apply_change() {
    local action=$1
    target=$service
    if [[ $action == ua || $action == warp ]]; then target=$session; fi
    running=no
    if systemctl is-active --quiet "$target" || systemctl is-active --quiet "$service"; then
        running=yes
    fi
    if [[ $target == "$session" ]]; then
        WARP="$warp" python3 -I "$lib/guard.py" check
    fi
    echo '正在应用设置…'
    stage=$(mktemp -d /run/debian-chrome-change.XXXXXXXX)
    rollback=no
    trap restore_on_exit EXIT
    mkdir "$stage/old"
    cp -p config password "$units"/debian-chrome{,-session}.service "$stage/old/"
    if [[ -s cert.pem && -s key.pem ]]; then cp -p cert.pem key.pem "$stage/old/"; fi
    rollback=yes
    if [[ $action == warp ]]; then systemctl stop "$session"; fi
    if [[ $action == password || $action == reset-password ]]; then
        save_password
    else
        save_config
    fi
    if [[ $action == ssl ]]; then ensure_certificate; fi
    render_units
    systemctl daemon-reload
    if [[ $action == warp ]]; then
        if [[ $warp == yes ]]; then
            # Once WARP is selected, even a failed setup must not resume direct browsing.
            rollback=no
            bash "$lib/warp.sh" setup || fail '未启用直连。请在 WARP 菜单中重试或明确选择关闭。'
        else
            bash "$lib/warp.sh" stop
        fi
    fi
    load_config
    if [[ $running == yes ]]; then
        systemctl reset-failed "$target" 2>/dev/null || :
        systemctl restart "$target"
        if [[ $target == "$service" ]]; then
            python3 -I "$lib/check.py" "$scheme://127.0.0.1:$port/" --gateway
        fi
        echo '设置已生效。'
    else
        echo '设置已保存，将在下次启动服务时生效。'
    fi
    rollback=no
    case "$action" in
        port|ssl) show_endpoint ;;
        password|reset-password) show_info ;;
        ua|warp) printf '浏览器 UA  %s    WARP  %s\n' "$ua" "$warp" ;;
    esac
}

update() {
    echo '正在检查 GitHub 上 agueda3/debian-chrome 的 main 分支…'
    stage=$(mktemp -d /run/debian-chrome-fetch.XXXXXXXX)
    trap 'rm -rf -- "$stage"' EXIT
    timeout 45s python3 -I "$lib/fetch.py" "$stage/install.sh" ||
        fail '无法取得更新，当前安装未变。'
    bash -n "$stage/install.sh" || fail '更新脚本语法检查失败，当前安装未变。'
    # Only the downloaded installer takes the shared installation lock.
    bash "$stage/install.sh" --update
}

uninstall() {
    if [[ ${1:-} != --yes ]]; then
        read -rp '将永久删除服务、会话、配置、密码和证书。输入 uninstall 确认，回车取消：' reply
        [[ $reply == uninstall ]] || { echo '已取消卸载。'; exit 1; }
    fi
    systemctl disable --now "$service"
    systemctl stop "$session"
    bash "$lib/warp.sh" stop
    nft destroy table inet debian_chrome
    rm -f /etc/systemd/system/debian-chrome{,-session}.service
    systemctl daemon-reload
    cd /
    rm -rf /usr/local/lib/debian-chrome /etc/debian-chrome
    rm -f /usr/local/sbin/debian-chrome
    userdel dchrome-web
    userdel dchrome
    echo '已卸载。通过 APT 安装的软件包保留，避免影响其他服务。'
}

case ${1:-menu} in
    menu) menu; exit 0 ;;
    update) update; exit 0 ;;
    info|logs|status|warp-status) ;;
    ua|port|ssl|password|reset-password|warp|start|stop|restart|uninstall)
        exec 9>/run/debian-chrome-install.lock
        flock -n 9 || fail '已有安装或设置操作正在进行。' ;;
    *) echo '用法  sudo debian-chrome [menu|ua|port|password|ssl|warp|info|status|warp-status|start|stop|restart|logs|reset-password|update|uninstall]'; exit 0 ;;
esac

load_config
case "$1" in
    info) show_info ;;
    warp-status) warp_status ;;
    status) systemctl --no-pager --full status "$service" "$session" ;;
    start|stop|restart) systemctl "$1" "$service" "$session" ;;
    logs) journalctl -u "$service" -u "$session" -n 80 --no-pager ;;
    ua|port|ssl|password|reset-password|warp) select_change "$1"; apply_change "$1" ;;
    uninstall) uninstall "${2:-}" ;;
esac
