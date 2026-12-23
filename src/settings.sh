#!/bin/bash
# Shared by installation and the local management command.
declare -g defaults old_port ua port tls host warp cfg stage lib units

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
            /^# WARP_CHECK/c\IPAddressDeny=any\nIPAddressAllow=127.0.0.1/32\nInaccessiblePaths=-/run/systemd/resolve/io.systemd.Resolve -/run/nscd/socket\nExecStartPre=/bin/bash /usr/local/lib/debian-chrome/warp.sh verify' "$stage/session.service"
    fi
    install -m 644 "$stage/session.service" "$units/debian-chrome-session.service"
    install -m 644 "$stage/gateway.service" "$units/debian-chrome.service"
}
