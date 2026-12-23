#!/bin/bash
# Pure option tests. Never run package installation or touch system services.
set -euo pipefail
cd "$(dirname "$0")/.."
source src/installer.sh
source src/settings.sh
defaults=yes

choose_terminal_admin
[[ $terminal_admin == no ]]
choose_access_path
[[ $access_path =~ ^[a-f0-9]{32}$ ]]
parse_args --path /Team_A-9/
choose_access_path
[[ $access_path == Team_A-9 ]]
for value in / . .. //a a/b /a// 'a b' '%2e' '#a' 'a?' 'a;b' "$(printf '%097d' 1)"; do
    if normalize_path "$value"; then exit 1; fi
done
dpkg() { [[ $1 == --print-architecture ]]; echo "${test_arch:-amd64}"; }
choose_applications
[[ $browser == chrome && $chrome_persist == yes && $telegram == no ]]
for name in chrome chromium both; do
    parse_args --browser "$name"
    choose_browser
    [[ $browser == "$name" ]]
done
if (parse_args --browser other; choose_browser) 2>/dev/null; then exit 1; fi
test_arch=arm64 browser=''
choose_browser
[[ $browser == chrome ]]
test_arch=riscv64 browser=''
choose_browser
[[ $browser == chromium ]]
if (parse_args --browser both; choose_browser) 2>/dev/null; then exit 1; fi
test_arch=amd64
for answer in '' 1 2 3; do
    defaults=no browser=''
    prompt() { reply=$answer; }
    choose_browser
    case $answer in
        ''|1) [[ $browser == chrome ]] ;;
        2) [[ $browser == chromium ]] ;;
        3) [[ $browser == both ]] ;;
    esac
done
defaults=yes
parse_args --chrome-persist no --telegram yes --telegram-persist no
choose_applications
[[ $chrome_persist == no && $telegram == yes && $telegram_persist == no ]]
choose_settings
[[ $ua == native && $tls == yes && $warp == no ]]
(( port >= 12000 && port <= 59999 ))

# A blank answer at the interactive prompt has the same default as --defaults.
prompt() { [[ $1 == *'[4]'* ]]; reply=''; }
defaults=no ua=''
choose_settings
[[ $ua == native ]]
defaults=yes
for answer in '' n yes root; do
    defaults=no
    prompt() { reply=$answer; }
    choose_terminal_admin
    if [[ $answer == yes || $answer == root ]]; then [[ $terminal_admin == "$answer" ]]
    else [[ $terminal_admin == no ]]; fi
done
defaults=yes
parse_args --ua 1
choose_settings
[[ $ua == windows ]]
parse_args --ua windows
choose_settings
[[ $ua == windows ]]

parse_args --ua macOS --port random --ssl N --host 192.0.2.10
choose_settings
[[ $ua == macos && $tls == no && $host == 192.0.2.10 ]]
parse_args --ua 3 --ssl y
choose_settings
[[ $ua == linux && $tls == yes ]]
parse_args --ua 4
choose_settings
[[ $ua == native ]]
parse_args --ua native
choose_settings
[[ $ua == native ]]
if (main --update --defaults) 2>/dev/null; then exit 1; fi
if (main --update-menu --update) 2>/dev/null; then exit 1; fi
if (parse_args --warp yes; choose_settings) 2>/dev/null; then exit 1; fi
parse_args --warp yes --accept-warp-terms
choose_settings
[[ $warp == yes ]]
if (port=40000; choose_settings) 2>/dev/null; then exit 1; fi
if (warp=bad; choose_settings) 2>/dev/null; then exit 1; fi

for value in 22 25 0 0001 99999 65536 6000 10080 -1 xyz '443;id' '1234/'; do
    if valid_port "$value"; then
        echo "Should have rejected port $value" >&2
        exit 1
    fi
done
if (ua=unknown; choose_settings) 2>/dev/null; then exit 1; fi
if (tls=unknown; choose_settings) 2>/dev/null; then exit 1; fi
if (parse_args --port) 2>/dev/null; then exit 1; fi
echo 'Option tests passed.'
