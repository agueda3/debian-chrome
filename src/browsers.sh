#!/bin/bash
# Included in the installer and the management command.
browser_package_installed() {
    [[ $(dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null || :) == installed ]]
}

download_google_chrome() {
    local dir=$1 arch=$2 primary info filename sha
    local repo=https://dl.google.com/linux/chrome/deb
    local -a fetch=(curl -qfsSL --proto '=https' --retry 3 --connect-timeout 20)
    local -a isolated=(-o "Dir::Etc::sourcelist=$dir/google.sources" -o Dir::Etc::sourceparts=-
        -o "Dir::State::lists=$dir/lists" -o "Dir::State::status=$dir/status"
        -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= -o Acquire::Retries=3)

    # Only the Google Linux primary is trusted. Its signing subkeys rotate.
    # https://www.google.com/linuxrepositories/
    mkdir -m 700 "$dir/gnupg" || fail '无法创建临时密钥目录。'
    "${fetch[@]}" https://dl.google.com/linux/linux_signing_key.pub -o "$dir/google.asc" ||
        fail '无法下载 Google 软件签名公钥。'
    primary=$(gpg --batch --no-options --no-autostart --homedir "$dir/gnupg" \
        --with-colons --show-keys "$dir/google.asc" |
        awk -F: '$1 == "pub" {primary=1} primary && $1 == "fpr" {print $10; primary=0}') ||
        fail '无法读取 Google 软件签名公钥。'
    [[ $primary == EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796 ]] ||
        fail 'Google 软件签名公钥指纹不匹配，已取消安装。'

    # Let APT verify the signed index using its normal sandbox and key policy.
    # Never add this temporary source or key to the system trust store.
    if ! mkdir "$dir/lists" || ! touch "$dir/status"; then fail '无法创建临时 APT 目录。'; fi
    printf '%s\n' 'Types: deb' "URIs: $repo/" 'Suites: stable' 'Components: main' \
        "Architectures: $arch" "Signed-By: $dir/google.asc" > "$dir/google.sources" ||
        fail '无法配置临时 Google 软件源。'
    apt-get "${isolated[@]}" update --error-on=any || fail 'Google Chrome 软件源验证失败。'
    info=$(apt-cache "${isolated[@]}" --no-all-versions show google-chrome-stable) ||
        fail 'Google 软件源中没有适用的稳定版 Chrome。'
    filename=$(awk '$1 == "Filename:" {print $2}' <<< "$info")
    sha=$(awk '$1 == "SHA256:" {print $2}' <<< "$info")
    [[ $filename =~ ^pool/main/g/google-chrome-stable/google-chrome-stable_[0-9.-]+_${arch}\.deb$ &&
       $sha =~ ^[a-f0-9]{64}$ ]] || fail 'Google Chrome 软件包索引无效。'
    "${fetch[@]}" "$repo/$filename" -o "$dir/chrome.deb" || fail '下载 Google Chrome 失败。'
    printf '%s  %s\n' "$sha" "$dir/chrome.deb" | sha256sum --check --status - ||
        fail 'Google Chrome 软件包完整性校验失败。'
}

ensure_browsers() (
    local chrome=no chromium=no arch dir pkg
    local -a packages=() tools=() repair=()
    local -a install_cmd=(apt-get -o DPkg::Lock::Timeout=120 -o Acquire::Retries=3
        install -y --no-install-recommends --no-remove)
    case ${1:-} in
        chrome) chrome=yes ;;
        chromium) chromium=yes ;;
        both) chrome=yes chromium=yes ;;
        *) fail '浏览器只支持 chrome、chromium 或 both。' ;;
    esac

    if [[ $chromium == yes ]]; then
        for pkg in chromium chromium-l10n chromium-sandbox; do
            if ! browser_package_installed "$pkg"; then packages+=("$pkg")
            elif [[ $pkg == chromium && ! -x /usr/bin/chromium ]]; then
                packages+=(chromium)
                repair=(--reinstall)
            fi
        done
    fi
    if [[ $chrome == yes ]] && browser_package_installed google-chrome-stable; then
        if [[ -x /usr/bin/google-chrome-stable ]]; then chrome=no
        else repair=(--reinstall); fi
    fi
    if [[ $chrome == no && ${#packages[@]} == 0 ]]; then return 0; fi

    # Keep the caller's umask and EXIT trap intact. The _apt user needs to
    # traverse the temporary directory and read the key and local package.
    umask 022
    export DEBIAN_FRONTEND=noninteractive
    if [[ $chrome == yes ]]; then
        arch=$(dpkg --print-architecture)
        case $arch in
            amd64|arm64) ;;
            *) fail 'Google Chrome 仅支持 amd64 和 arm64，请选择 Chromium。' ;;
        esac
        for pkg in curl ca-certificates gpg; do
            if ! browser_package_installed "$pkg"; then tools+=("$pkg"); fi
        done
    fi
    apt-get -o Acquire::Retries=3 update || fail '无法更新系统软件源。'
    if [[ $chrome == yes ]]; then
        if ((${#tools[@]})); then
            "${install_cmd[@]}" "${tools[@]}" || fail '无法安装 Google Chrome 下载和验证工具。'
        fi
        dir=$(mktemp -d /var/tmp/debian-chrome-apt.XXXXXXXX) || fail '无法创建临时下载目录。'
        trap 'rm -rf -- "${dir:?}"' EXIT
        chmod 755 "$dir" || fail '无法设置临时下载目录权限。'
        download_google_chrome "$dir" "$arch"
        # The official package maintains its own Signed-By source for updates.
        packages+=("$dir/chrome.deb")
    fi
    "${install_cmd[@]}" "${repair[@]}" "${packages[@]}" || fail '无法安装所选浏览器。'
    if [[ $chrome == yes && ! -x /usr/bin/google-chrome-stable ]] ||
        [[ $chromium == yes && ! -x /usr/bin/chromium ]]; then
        fail '安装后找不到浏览器程序。'
    fi
)
