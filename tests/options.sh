#!/bin/bash
# Pure option tests. Never run package installation or touch system services.
set -euo pipefail
cd "$(dirname "$0")/.."
source src/installer.sh
source src/settings.sh
defaults=yes

choose_settings
[[ $ua == windows && $tls == yes && $warp == no ]]
(( port >= 12000 && port <= 59999 ))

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
