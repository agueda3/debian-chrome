#!/bin/bash
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $EUID == 0 ]] || { echo '请使用 sudo debian-chrome 运行。' >&2; exit 1; }
cd /etc/debian-chrome
# shellcheck source=/dev/null
source ./config
service=debian-chrome
session=debian-chrome-session

show_info() {
    local scheme=http address=${HOST:?}
    if [[ $TLS == yes ]]; then scheme=https; fi
    if [[ $address == *:* ]]; then address="[$address]"; fi
    printf '\n地址  %s://%s:%s/\n账号  chrome\n密码  %s\nUA    %s\n' \
        "$scheme" "$address" "$PORT" "$(<password)" "$UA"
    printf 'WARP  %s\n' "$WARP"
    if [[ $TLS == yes ]]; then
        echo '请先核对自签名证书指纹，再输入密码。'
        openssl x509 -in cert.pem -noout -sha256 -fingerprint
    else
        echo '警告！HTTP 将明文传输密码、键盘输入和画面，仅适用于受信网络。'
    fi
    printf '请在云安全组和防火墙中仅向自己的 IP 放行 TCP %s。\n' "$PORT"
    echo '如 VPS 使用 NAT，请将地址中的内网 IP 换成公网 IP，并检查端口映射。'
}

case ${1:-help} in
    info) show_info ;;
    warp-status)
        if [[ $WARP == yes ]]; then bash /usr/local/lib/debian-chrome/warp.sh status
        else echo '浏览器未配置 WARP。'; fi ;;
    status) systemctl --no-pager --full status "$service" "$session" ;;
    start|stop|restart) systemctl "$1" "$service" "$session" ;;
    logs) journalctl -u "$service" -u "$session" -n 80 --no-pager ;;
    reset-password)
        openssl rand -hex 16 > password.new
        mv -f password.new password
        systemctl restart "$service" "$session"
        show_info
        ;;
    uninstall)
        if [[ ${2:-} != --yes ]]; then
            read -rp '这会删除远程会话、登录密码和证书。输入 uninstall 确认：' reply
            [[ $reply == uninstall ]] || exit 1
        fi
        systemctl disable --now "$service"
        systemctl stop "$session"
        bash /usr/local/lib/debian-chrome/warp.sh stop
        nft destroy table inet debian_chrome
        rm -f /etc/systemd/system/debian-chrome{,-session}.service
        systemctl daemon-reload
        cd /
        rm -rf /usr/local/lib/debian-chrome /etc/debian-chrome
        rm -f /usr/local/sbin/debian-chrome
        userdel dchrome-web
        userdel dchrome
        echo '已卸载。通过 APT 安装的软件包保留，避免影响其他服务。'
        ;;
    *) echo '用法  sudo debian-chrome {info|status|warp-status|start|stop|restart|logs|reset-password|uninstall}' ;;
esac
