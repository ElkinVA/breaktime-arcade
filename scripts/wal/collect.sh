#!/usr/bin/env bash
# One primary per textfile collector. Supply libpq connection settings separately.
set -euo pipefail
slot=${1:?provide a physical replication slot}
directory=${2:?provide an existing textfile collector directory}
[[ "$slot" =~ ^[a-z0-9_]{1,63}$ ]] || exit 2
test -d "$directory"
file=$(mktemp "$directory/.wal.XXXXXXXX")
trap 'rm -f "$file"' EXIT
export PGCONNECT_TIMEOUT=5
export PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=5000'
psql -XqAt -w -v ON_ERROR_STOP=1 -v wal_slot="$slot" -f "$(dirname "$0")/observe.sql" >"$file"
test "$(wc -l <"$file")" = 8
chmod 0644 "$file"
mv -f "$file" "$directory/skipster_wal.prom"
