#!/bin/bash
# A small local Pinyin profile. No cloud candidates or persistent typing history.
start_pinyin() {
    local base=$XDG_RUNTIME_DIR/fcitx-home
    local disabled=clipboard,cloudpinyin,wayland,waylandim,kimpanel,notificationitem
    if [[ $1 == telegram ]]; then disabled+=,xim; fi
    mkdir -p "$base/config/fcitx5" "$base/cache" "$base/data" || return 1
    cat > "$base/config/fcitx5/profile" <<'PROFILE' || return 1
[Groups/0]
Name=Default
Default Layout=us
DefaultIM=pinyin

[Groups/0/Items/0]
Name=keyboard-us
Layout=

[Groups/0/Items/1]
Name=pinyin
Layout=

[GroupOrder]
0=Default
PROFILE
    XDG_CONFIG_HOME="$base/config" XDG_DATA_HOME="$base/data" XDG_CACHE_HOME="$base/cache" \
        fcitx5 -D -u classicui --disable="$disabled" &
    local daemon=$! i
    for ((i=0; i<100; i++)); do
        if fcitx5-remote --check &>/dev/null; then
            export XMODIFIERS=@im=fcitx GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx
            return 0
        fi
        kill -0 "$daemon" || return 1
        sleep 0.1
    done
    kill "$daemon" 2>/dev/null || :
    return 1
}
