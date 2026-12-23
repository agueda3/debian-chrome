#!/bin/bash
set -euo pipefail
umask 077
extension=()
case ${1-chromium} in
    chromium)
        executable=chromium
        state=/var/lib/debian-chrome-browser
        temporary='temporary-browser'
        extension=(--load-extension=/usr/local/lib/debian-chrome/extension) ;;
    chrome)
        executable=google-chrome-stable
        state=/var/lib/debian-chrome-google
        temporary='temporary-chrome' ;;
    *) exit 1 ;;
esac
# Missing settings mean an upgrade from the original incognito-only browser.
privacy=()
if [[ ${CHROME_PERSIST:-no} == yes ]]; then
    HOME=$state
    mkdir -p "$HOME/Downloads"
else
    HOME="$HOME/$temporary"
    mkdir -p "$HOME"
    trap 'rm -rf -- "$HOME"' EXIT
    if [[ ${CHROME_PERSIST:-private} == private ]]; then privacy=(--incognito); fi
fi
export HOME

case "$UA" in
    windows) platform="Windows NT 10.0; Win64; x64" ;;
    macos)   platform="Macintosh; Intel Mac OS X 10_15_7" ;;
    linux)   platform="X11; Linux x86_64" ;;
    native)  platform='' ;;
    *) exit 1 ;;
esac
ua_flags=()
if [[ -n $platform ]]; then
    version=$("$executable" --version)
    [[ $version =~ ([0-9]+)\. ]]
    ua_flags=("--user-agent=Mozilla/5.0 ($platform) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${BASH_REMATCH[1]}.0.0.0 Safari/537.36")
fi

network=()
case "$WARP" in
    yes) bash /usr/local/lib/debian-chrome/warp.sh verify || exit 42
         network=(--proxy-server=socks5://127.0.0.1:40000 --disable-quic
                 --force-webrtc-ip-handling-policy=disable_non_proxied_udp
                 --dns-prefetch-disable) ;;
    no) network=(--no-proxy-server) ;;
    *) exit 1 ;;
esac

env -u NOTIFY_SOCKET "$executable" --lang=zh-CN --ozone-platform=x11 --gtk-version=3 \
    "${extension[@]}" \
    --user-data-dir="$HOME/profile" "${ua_flags[@]}" "${network[@]}" \
    "${privacy[@]}" --start-maximized --no-first-run --no-default-browser-check \
    --disable-sync --disable-background-mode --disable-background-networking --disable-search-engine-choice-screen \
    --disable-dev-shm-usage --disable-breakpad --disable-logging
