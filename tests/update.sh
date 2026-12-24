#!/bin/bash
# Exercise the bundled updater entirely under a private temp directory.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
source install.sh
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
cfg=$root/config
lib=$root/lib
bin=$root/debian-chrome
units=$root/units
mkdir "$cfg" "$units" "$lib"

# Test the WARP-enabled, privileged-port case without a real WARP registration.
printf '%s\n' UA=macos PORT=443 TLS=yes HOST=192.0.2.1 WARP=yes > "$cfg/config"
touch "$cfg/managed" "$cfg/warp-managed"
for file in password cert.pem key.pem cert-host; do
    openssl rand -hex 16 > "$cfg/$file"
done
cp -a "$cfg" "$root/original"
echo old > "$lib/previous"
for file in "$bin" "$units"/debian-chrome{,-session}.service; do echo old > "$file"; done
chmod 755 "$bin"

systemctl() {
    echo "$*" >> "$root/actions"
    case $1 in
        show)
            if [[ -f $root/transient ]]; then echo activating
            elif [[ -f $root/running ]]; then echo active
            else echo inactive; fi ;;
        is-active) [[ -f $root/running ]] ;;
        stop) rm -f "$root/running" ;;
        start)
            if [[ -f $lib/terminal.service ]] &&
                grep -Fxq 'StateDirectory=debian-chrome-terminal' "$lib/terminal.service"; then
                [[ $(<"$root/new-account") == "$root/terminal" ]] || exit 2
                mkdir -p "$root/terminal"
            fi
            touch "$root/running" ;;
        daemon-reload|reset-failed) ;;
        *) exit 2 ;;
    esac
}

python3() {
    [[ $1 == -I && $2 == */guard.py && $3 == check && $WARP == yes ]] ||
        [[ $1 == -I && $2 == "$lib/check.py" && $3 == https://127.0.0.1:443/ && ! -f $root/fail ]]
}

main_update() {
    stage=$(mktemp -d "$root/stage.XXXXXXXX")
    # Match the installer's cleanup for errors before update_installation
    # takes over the EXIT trap (including a conflicting documents directory).
    trap 'rm -rf -- "$stage"' EXIT
    unpack_files
    # shellcheck source=src/settings.sh
    source "$stage/settings.sh"
    terminal_ready() { :; }
    check_terminal_account() {
        if [[ -f $root/new-account ]]; then check_terminal_home; fi
    }
    getent() {
        [[ $* == 'passwd dchrome-term' ]] || return 1
        printf 'dchrome-term:x:123:123::%s:/bin/bash\n' "$(<"$root/new-account")"
    }
    usermod() {
        [[ $# == 3 && $1 == -d && $3 == dchrome-term && ! -e $root/running ]] || exit 2
        [[ $2 == "$root/terminal" || $2 == /run/debian-chrome-terminal ]] || exit 2
        printf '%s\n' "$2" > "$root/new-account"
    }
    install_desktop_dependencies() { :; }
    ensure_browsers() { [[ $1 == chromium ]]; }
    install_editor_locale() { mkdir -p "$lib/locale"; }
    # No real system account is needed to check the directory's owner.
    stat() {
        if [[ $* == "-c %U:%G -- $root/terminal" ]]; then
            if [[ -e $root/foreign-terminal ]]; then echo root:root; else echo dchrome-term:dchrome; fi
            return
        fi
        [[ $* == "-c %U:%G -- $root/documents" || $* == "-c %U:%G -- $root/google" ]] || exit 2
        if [[ -e $root/foreign ]]; then echo root:root; else echo dchrome:dchrome; fi
    }
    create_terminal_account() { printf '%s\n' "$terminal_home" > "$root/new-account"; }
    create_telegram_account() { touch "$root/tg-account"; }
    # Called from the installer's EXIT handler after a simulated failure.
    # shellcheck disable=SC2329,SC2317
    userdel() {
        if [[ $1 == dchrome-term ]]; then rm "$root/new-account"; else rm "$root/tg-account"; fi
    }
    # shellcheck source=src/update.sh
    source "$stage/update.sh"
    # Called by the bundled rollback handler on EXIT.
    # shellcheck disable=SC2329,SC2317
    remove_empty_state() {
        if [[ $1 == "$root/terminal" && -d $1 ]]; then rmdir "$1"; fi
    }
    update_installation
}
run_update() {
    # Start a separate Bash, like the downloaded installer. A subshell can
    # run EXIT while function-local variables are still visible.
    export -f main_update systemctl python3
    bash -euo pipefail -c '
        source install.sh
        root=$1 cfg=$1/config lib=$1/lib bin=$1/debian-chrome units=$1/units documents=$1/documents
        google_state=$1/google terminal_home=$1/terminal
        main_update
    ' _ "$root"
}

touch "$root/running" "$root/transient"
if run_update; then exit 1; fi
[[ -f $root/running && $(<"$lib/previous") == old ]]
if grep -q '^stop ' "$root/actions"; then exit 1; fi

rm "$root/transient"
# An old desktop must not adopt an existing path, even if the owner matches.
mkdir "$root/documents"
if run_update; then exit 1; fi
rmdir "$root/documents"
ln -s "$root/missing" "$root/documents"
if run_update; then exit 1; fi
rm "$root/documents"
mkdir "$root/google"
if run_update; then exit 1; fi
rmdir "$root/google"
ln -s "$root/missing" "$root/google"
if run_update; then exit 1; fi
rm "$root/google"
mkdir "$root/terminal"
if run_update; then exit 1; fi
rmdir "$root/terminal"
ln -s "$root/missing" "$root/terminal"
if run_update; then exit 1; fi
rm "$root/terminal"
if grep -q '^stop ' "$root/actions"; then exit 1; fi
touch "$root/fail"
status=0
run_update || status=$?
[[ $status == 1 && -f $root/running && $(<"$lib/previous") == old && $(<"$bin") == old ]]
grep -qx old "$units/debian-chrome-session.service"
[[ ! -e $units/debian-chrome-terminal.service && ! -e $root/new-account ]]
[[ ! -e $units/debian-chrome-ssh.socket && ! -e $units/debian-chrome-ssh@.service ]]
[[ ! -e $root/terminal ]]
[[ ! -e $units/debian-chrome-telegram.service && ! -e $root/tg-account ]]
diff -r "$root/original" "$cfg"

rm "$root/fail"
run_update >/dev/null
grep -Eq '^[a-f0-9]{32}$' "$cfg/access-path"
cp -p "$cfg/access-path" "$root/original/"
[[ -f $root/running && -x $bin && ! -f $lib/previous ]]
cmp "$lib/session.sh" src/session.sh
cmp "$lib/tint2rc" src/tint2rc
cmp "$lib/taskmenu.py" src/taskmenu.py
diff -r src/openbox-3 "$lib/openbox-3"
cmp "$lib/downloads.py" src/downloads.py
cmp "$lib/terminal.py" src/terminal.py
cmp "$lib/terminal.sh" src/terminal.sh
cmp "$lib/browsers.sh" src/browsers.sh
cmp "$bin" src/manage.sh
cmp "$units/debian-chrome-terminal.service" src/terminal.service
cmp "$units/debian-chrome-ssh.socket" src/ssh.socket
cmp "$units/debian-chrome-ssh@.service" src/ssh@.service
cmp "$lib/ssh.sh" src/ssh.sh
[[ $(<"$root/new-account") == "$root/terminal" && -d $root/terminal ]]
grep -q '^IPAddressDeny=any' "$units/debian-chrome-session.service"
grep -Fxq 'StateDirectory=debian-chrome-documents' "$units/debian-chrome-session.service"
grep -Fxq 'StateDirectory=debian-chrome-google' "$units/debian-chrome-session.service"
grep -q '^AmbientCapabilities=CAP_NET_BIND_SERVICE' "$units/debian-chrome.service"
grep -q '^LoadCredential=key:' "$units/debian-chrome.service"
diff -r "$root/original" "$cfg"

# Migrate a release whose terminal used its runtime directory as HOME.
sed -i '/^StateDirectory=debian-chrome-terminal$/d' "$lib/terminal.service" "$units/debian-chrome-terminal.service"
rmdir "$root/terminal"
echo /run/debian-chrome-terminal > "$root/new-account"
touch "$root/fail"
if run_update; then exit 1; fi
[[ $(<"$root/new-account") == /run/debian-chrome-terminal && ! -e $root/terminal && -f $root/running ]]
rm "$root/fail"
run_update
[[ $(<"$root/new-account") == "$root/terminal" && -d $root/terminal ]]
echo saved > "$root/terminal/keep"

: > "$root/actions"
touch "$root/foreign-terminal"
if run_update; then exit 1; fi
rm "$root/foreign-terminal"
mkdir "$root/documents"
echo saved > "$root/documents/note.txt"
mkdir "$root/google"
echo saved > "$root/google/old"
touch "$root/foreign"
if run_update; then exit 1; fi
rm "$root/foreign"
run_update
[[ ! -s $root/actions && -f $root/running ]]
diff -r "$root/original" "$cfg"

rm "$root/running"
echo old > "$lib/session.sh"
run_update
[[ ! -f $root/running ]]
grep -Fxq saved "$root/documents/note.txt"
grep -Fxq saved "$root/google/old"
grep -Fxq saved "$root/terminal/keep"
cmp "$lib/session.sh" src/session.sh
diff -r "$root/original" "$cfg"
if compgen -G "$root/lib.update.*" || compgen -G "$root/stage.*"; then exit 1; fi
echo 'Update tests passed.'
