#!/usr/bin/env bash
# Independent verifier. Only timestamps and status reach the textfile collector.
set -euo pipefail
journal=${1:?journal}
directory=${2:?textfile collector directory}
test -d "$directory"
file=$(mktemp "$directory/.assets.XXXXXXXX")
trap 'rm -f "$file"' EXIT
start=$(date +%s)
ok=0
if timeout -k 30 1800 python manage.py asset_transfer "$journal" check; then
    ok=1
fi
printf 'ba_asset_check_started_seconds %s\nba_asset_check_success %s\n' "$start" "$ok" >"$file"
chmod 0644 "$file"
mv -f "$file" "$directory/skipster_assets.prom"
test "$ok" = 1
