#!/bin/bash
# Validate the Chrome download chain without network, APT changes or root.
set -euo pipefail
cd "$(dirname "$0")/.."
source src/browsers.sh
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
fail() { echo "$*" >&2; exit 1; }
fingerprint=EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796

curl() {
    local output=${!#}
    [[ $* == *"--proto =https"* && $* == *"https://dl.google.com/linux/"* ]] || return 1
    case $output in
        "$root"/*/google.asc) echo key > "$output" ;;
        "$root"/*/chrome.deb) echo package > "$output" ;;
        *) return 1 ;;
    esac
}
gpg() {
    printf 'pub:\nfpr:::::::::%s:\n' "$fingerprint"
    if [[ $scenario == extra-key ]]; then printf 'pub:\nfpr:::::::::BAD:\n'; fi
}
apt-get() {
    [[ $* == *"Dir::Etc::sourceparts=-"* && $* == *"update --error-on=any"* &&
        $* != *"install"* && $scenario != bad-index ]] || return 1
    grep -Fxq "Signed-By: $root/$scenario/google.asc" "$root/$scenario/google.sources"
}
apt-cache() {
    local suffix=amd64
    if [[ $scenario == wrong-arch ]]; then suffix=arm64; fi
    echo "Filename: pool/main/g/google-chrome-stable/google-chrome-stable_150.1-1_${suffix}.deb"
    printf 'SHA256: %s\n' "$digest"
}

digest=$(echo package | sha256sum | cut -d' ' -f1)
for scenario in valid extra-key bad-index wrong-arch bad-hash; do
    mkdir "$root/$scenario"
    if [[ $scenario == bad-hash ]]; then digest=$(printf '%064d' 0); fi
    if (download_google_chrome "$root/$scenario" amd64) 2>"$root/error"; then
        [[ $scenario == valid && $(<"$root/$scenario/chrome.deb") == package ]]
    else
        [[ $scenario != valid && -s $root/error ]]
        [[ $scenario == bad-hash || ! -e $root/$scenario/chrome.deb ]]
    fi
done
echo 'Package verification tests passed.'
