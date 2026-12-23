#!/bin/bash
# Shared by installation and the local management command.
declare -g defaults old_port ua port tls host warp cfg stage lib units
sudo_rule=/etc/sudoers.d/debian-chrome-terminal
declare -g chrome_persist telegram telegram_persist browser
declare -g access_path

valid_access_path() {
    local LC_ALL=C
    [[ $1 =~ ^[A-Za-z0-9_-]{1,96}$ ]]
}

normalize_path() {
    local value=${1#/}
    value=${value%/}
    if [[ -z $1 || $1 == random ]]; then
        access_path=$(openssl rand -hex 16) || return 1
    elif valid_access_path "$value"; then
        access_path=$value
    else
        return 1
    fi
}

save_access_path() {
    valid_access_path "$access_path" || fail '访问目录无效。'
    printf '%s\n' "$access_path" > "$cfg/access-path.new"
    chmod 600 "$cfg/access-path.new"
    mv -f "$cfg/access-path.new" "$cfg/access-path"
}

load_desktop_config() {
    # Before browser selection all desktops used Chromium, even with desktop.conf.
    DESKTOP_BROWSER=chromium
    CHROME_PERSIST=private TELEGRAM=no TELEGRAM_PERSIST=yes
    if [[ -f $cfg/desktop.conf ]]; then
        # shellcheck source=/dev/null
        source "$cfg/desktop.conf"
    fi
    case $DESKTOP_BROWSER in
        chrome|chromium|both) browser=$DESKTOP_BROWSER ;;
        *) fail '浏览器设置无效，请检查 desktop.conf。' ;;
    esac
    chrome_persist=$CHROME_PERSIST telegram=$TELEGRAM telegram_persist=$TELEGRAM_PERSIST
}

save_desktop_config() {
    printf 'DESKTOP_BROWSER=%s\nCHROME_PERSIST=%s\nTELEGRAM=%s\nTELEGRAM_PERSIST=%s\n' \
        "$browser" "$chrome_persist" "$telegram" "$telegram_persist" > "$cfg/desktop.conf.new"
    chmod 600 "$cfg/desktop.conf.new"
    mv -f "$cfg/desktop.conf.new" "$cfg/desktop.conf"
}

browser_label() {
    case $1 in
        chrome) echo 'Google Chrome' ;;
        chromium) echo 'Chromium' ;;
        both) echo 'Google Chrome + Chromium' ;;
    esac
}

browser_choice() {
    case ${1,,} in
        1|chrome) browser=chrome ;;
        2|chromium) browser=chromium ;;
        3|both) browser=both ;;
        *) return 1 ;;
    esac
}

install_telegram() {
    if [[ -x /usr/bin/telegram-desktop ]]; then return; fi
    local repo=/etc/apt/sources.list.d/debian-chrome-backports.sources
    export DEBIAN_FRONTEND=noninteractive
    apt-get -o Acquire::Retries=3 update
    if ! apt-cache show telegram-desktop &>/dev/null; then
        [[ ! -e $repo && ! -L $repo ]] || fail '当前软件源没有可用的 telegram-desktop。'
        printf '%s\n' 'Types: deb' 'URIs: https://deb.debian.org/debian' \
            'Suites: trixie-backports' 'Components: main' \
            'Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg' > "$repo"
        chmod 644 "$repo"
        apt-get -o Acquire::Retries=3 update
    fi
    apt-get -o DPkg::Lock::Timeout=120 -o Acquire::Retries=3 install \
        --no-install-recommends --no-remove -y telegram-desktop
}

terminal_ready() {
    local i
    for ((i=0; i<80; i++)); do
        if [[ -p /run/debian-chrome-terminal/open && -S /run/debian-chrome/clear.sock &&
              ( ! -f $lib/ssh.socket || -S /run/debian-chrome-ssh/console.sock ) &&
              -S /run/debian-chrome-telegram/clear.sock ]] &&
            systemctl is-active -q debian-chrome-terminal; then
            if [[ ${telegram:-no} != yes || -p /run/debian-chrome-telegram/open ]]; then return 0; fi
        fi
        sleep 0.25
    done
    echo '终端或 Telegram 服务未就绪。' >&2
    return 1
}

terminal_mode() {
    if [[ -f $cfg/terminal-root ]]; then echo root
    elif [[ -f $sudo_rule ]]; then echo yes
    else echo no; fi
}

set_terminal_admin() {
    local file
    if [[ $1 == no ]]; then
        rm -f "$sudo_rule" "$cfg/terminal-root"
        return
    fi
    [[ -f $lib/terminal.service && -f $units/debian-chrome-terminal.service &&
       $(id -gn dchrome-term) == dchrome-term && $(id -u dchrome-term) != 0 ]] ||
        fail '请先完整更新桌面。'
    if [[ $1 == root ]]; then
        [[ -f $lib/ssh.socket ]] || fail '请先选择 10 更新 SSH 终端。'
        rm -f "$sudo_rule"
        install -m 600 /dev/null "$cfg/terminal-root"
        return
    fi
    [[ $1 == yes ]] || fail '无效的 SSH 账号模式。'
    file=$(mktemp /etc/sudoers.d/.debian-chrome.XXXXXXXX)
    printf '%s\n' 'dchrome-term ALL=(root) NOPASSWD: /usr/bin/su ""' > "$file"
    chmod 0440 "$file"
    if ! visudo -cqf "$file"; then
        rm -f "$file"
        fail 'sudo 授权规则检查失败。'
    fi
    rm -f "$cfg/terminal-root"
    mv -fT "$file" "$sudo_rule"
}

choose_password() {
    if [[ $defaults == yes ]]; then return; fi
    local confirmation
    while :; do
        printf '设置浏览器外部访问密码 [输入隐藏，回车随机生成]：' >&2
        IFS= read -rs access_password </dev/tty || fail '无法读取密码'
        printf '\n' >&2
        if [[ -z $access_password ]]; then return; fi
        if [[ $access_password =~ [[:cntrl:]] || ! $access_password =~ [^[:space:]] ||
              ${#access_password} -gt 256 ]]; then
            echo '密码请使用不超过 256 个字符的可见文字，不能全为空白。'
            continue
        fi
        printf '再次输入密码：' >&2
        IFS= read -rs confirmation </dev/tty || fail '无法读取密码'
        printf '\n' >&2
        if [[ $access_password == "$confirmation" ]]; then
            if ((${#access_password} < 12)); then echo '提示：公网使用建议选择至少 12 位的随机密码。'; fi
            return
        fi
        echo '两次密码不一致，请重新输入。'
    done
}

valid_port() {
    [[ $1 =~ ^[1-9][0-9]{0,4}$ ]] && (( $1 <= 65535 )) || return 1
    # Ports that desktop Chrome blocks as unsafe.
    case "$1" in
        1|7|9|11|13|15|17|19|20|21|22|23|25|37|42|43|53|69|77|79|87|95|101|102|103|104|\
        109|110|111|113|115|117|119|123|135|137|139|143|161|179|389|427|465|512|513|514|\
        515|526|530|531|532|540|548|554|556|563|587|601|636|989|990|993|995|1719|1720|\
        1723|2049|3659|4045|5060|5061|6000|6566|666[5-9]|6697|10080) return 1 ;;
    esac
    if command -v ss >/dev/null && [[ -n $(ss -H -ltn "sport = :$1") ]]; then
        [[ $1 == "$old_port" ]] && systemctl is-active --quiet debian-chrome.service || return 1
    fi
    return 0
}

random_port() {
    local i candidate
    for ((i=0; i<100; i++)); do
        candidate=$(shuf -i 12000-59999 -n 1)
        if [[ $candidate != 40000 && $candidate != "$old_port" ]] && valid_port "$candidate"; then
            printf '%s\n' "$candidate"
            return
        fi
    done
    fail '没有找到可用端口'
}

save_config() {
    printf 'UA=%s\nPORT=%s\nTLS=%s\nHOST=%s\nWARP=%s\n' "$ua" "$port" "$tls" "$host" "$warp" > "$cfg/config.new"
    chmod 600 "$cfg/config.new"
    mv -f "$cfg/config.new" "$cfg/config"
}

save_password() {
    if [[ -n $access_password ]]; then
        printf '%s\n' "$access_password" > "$cfg/password.new"
    else
        openssl rand -hex 16 > "$cfg/password.new"
    fi
    unset access_password
    mv -f "$cfg/password.new" "$cfg/password"
    chmod 600 "$cfg/password"
}

ensure_certificate() {
    if [[ $tls == yes ]]; then
        if [[ ! -s $cfg/key.pem || ! -s $cfg/cert.pem ]] ||
            ! openssl x509 -in "$cfg/cert.pem" -checkend 604800 -noout >/dev/null ||
            ! grep -Fqx "$host" "$cfg/cert-host" 2>/dev/null; then
            openssl req -new -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
                -noenc -days 365 -sha256 -subj '/CN=debian-chrome' \
                -addext "subjectAltName=IP:$host,IP:127.0.0.1,IP:::1,DNS:localhost" \
                -addext 'basicConstraints=critical,CA:FALSE' \
                -keyout "$stage/key.pem" -out "$stage/cert.pem"
            install -m 600 "$stage/key.pem" "$stage/cert.pem" "$cfg/"
            printf '%s\n' "$host" > "$cfg/cert-host"
        fi
    fi
}

# Always render from pristine templates. Options must be reversible.
render_units() {
    cp "$lib/session.service" "$lib/gateway.service" "$stage/"
    if [[ $tls == yes ]]; then
        sed -i '/^# TLS_CREDENTIALS/c\LoadCredential=cert:/etc/debian-chrome/cert.pem\nLoadCredential=key:/etc/debian-chrome/key.pem' "$stage/gateway.service"
    fi
    if ((port < 1024)); then
        sed -i '/^# PRIVILEGED_PORT/c\AmbientCapabilities=CAP_NET_BIND_SERVICE' "$stage/gateway.service"
    fi
    if [[ $warp == yes ]]; then
        sed -i '/^# WARP_UNIT/c\After=warp-svc.service\nWants=warp-svc.service
            /^# WARP_CHECK/c\IPAddressDeny=any\nIPAddressAllow=127.0.0.1/32\nInaccessiblePaths=-/run/systemd/resolve/io.systemd.Resolve -/run/nscd/socket' "$stage/session.service"
    fi
    install -m 644 "$stage/session.service" "$units/debian-chrome-session.service"
    install -m 644 "$stage/gateway.service" "$units/debian-chrome.service"
    if [[ -f $lib/terminal.service ]]; then
        install -m 644 "$lib/terminal.service" "$units/debian-chrome-terminal.service"
        install -m 644 "$lib/telegram.service" "$units/debian-chrome-telegram.service"
        if [[ -f $lib/ssh.socket ]]; then
            install -m 644 "$lib/ssh.socket" "$units/debian-chrome-ssh.socket"
            install -m 644 "$lib/ssh@.service" "$units/debian-chrome-ssh@.service"
        fi
    fi
}
