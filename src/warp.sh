#!/bin/bash
# Only setup runs after explicit opt-in. Never change an unrelated WARP installation.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
marker=/etc/debian-chrome/warp-managed
repo=/etc/apt/sources.list.d/debian-chrome-warp.list
key=/etc/apt/keyrings/debian-chrome-warp.asc

die() { echo "WARP：$*" >&2; exit 1; }

probe() {
    local reply
    reply=$(curl -qfsS --connect-timeout 4 --max-time 7 --noproxy '' \
        --proxy socks5h://127.0.0.1:40000 https://www.cloudflare.com/cdn-cgi/trace) || return 1
    grep -Eq '^warp=(on|plus)$' <<< "$reply"
}

check_proxy() {
    local n
    for ((n=1; n<=8; n++)); do
        if probe 2>/dev/null; then
            echo '已验证 Cloudflare WARP 出口。'
            return
        fi
        sleep 2
    done
    die '未验证到 WARP 出口，浏览器不会回退直连。请检查 warp-cli status 和 UDP 连通性。'
}

install_client() {
    umask 022
    case $(dpkg --print-architecture) in
        amd64|arm64) ;;
        *) die '官方客户端需要 amd64 或 arm64。' ;;
    esac
    install -d -m 755 /etc/apt/keyrings
    local file
    file=$(mktemp /run/debian-chrome-key.XXXXXXXX)
    curl -qfsSL --proto '=https' --proto-redir '=https' --max-time 30 --retry 2 \
        https://pkg.cloudflareclient.com/pubkey.gpg -o "$file"
    grep -q '^-----BEGIN PGP PUBLIC KEY BLOCK-----' "$file" || die '官方软件源公钥格式异常。'
    install -m 644 "$file" "$key"
    rm -f "$file"
    printf 'deb [signed-by=%s] https://pkg.cloudflareclient.com/ trixie main\n' "$key" > "$repo"
    chmod 644 "$repo"
    apt-get -o Acquire::Retries=3 update
    apt-get -o DPkg::Lock::Timeout=120 install --no-install-recommends --no-remove -y cloudflare-warp
}

cli() { timeout 25 warp-cli --accept-tos --no-ansi "$@"; }

setup() {
    export DEBIAN_FRONTEND=noninteractive
    if ! command -v curl >/dev/null; then
        umask 022
        apt-get -o Acquire::Retries=3 update
        apt-get -o DPkg::Lock::Timeout=120 install --no-install-recommends --no-remove -y curl
    fi
    if [[ ! -f $marker ]]; then
        if command -v warp-cli >/dev/null || [[ -e /var/lib/cloudflare-warp || -e /etc/cloudflare-warp ]]; then
            if ss -H -ltnp 'sport = :40000' | grep -F '127.0.0.1:40000' | grep -F 'warp-svc' >/dev/null && probe; then
                echo '使用已验证的本地 WARP 代理，不修改已有客户端。'
                return
            fi
            die '检测到现有 Cloudflare 客户端。请先自行配置 WARP 本地代理 127.0.0.1:40000，或选择关闭本项目的 WARP。'
        fi
        [[ -z $(ss -H -ltn 'sport = :40000') ]] || die '本地端口 40000 已占用。'
        touch "$marker"
    fi
    if ! command -v warp-cli >/dev/null; then install_client; fi
    systemctl enable --now warp-svc.service
    local n settings
    for ((n=0; n<20; n++)); do
        if cli status &>/dev/null; then break; fi
        sleep 1
    done
    if ! cli registration show &>/dev/null; then cli registration new; fi
    cli tunnel protocol set MASQUE
    cli mode proxy
    cli proxy port 40000
    settings=$(cli settings list)
    grep -Eiq 'WarpProxy|proxy.*40000' <<< "$settings" || die '无法确认本地代理模式，已取消连接。'
    cli connect
    check_proxy
}

case "$1" in
    setup) setup ;;
    verify) check_proxy ;;
    status)
        probe || die '代理离线或出口验证未通过。'
        echo '已验证 Cloudflare WARP 出口。' ;;
    stop)
        if [[ -f $marker ]] && command -v warp-cli >/dev/null; then
            systemctl disable --now warp-svc.service
        fi ;;
    *) exit 2 ;;
esac
