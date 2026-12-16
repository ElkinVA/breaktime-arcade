#!/usr/bin/env bash
# Offline stub checks. No Docker daemon or registry required.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -f "$work"/{docker,sleep,count,out}; rmdir "$work"' EXIT
export work
cat > "$work/docker" <<'STUB'
#!/usr/bin/env bash
set -eu
test "$1" = pull
echo "$2" >> "$work/count"
if (( $(wc -l < "$work/count") <= failures )); then
    echo "$message ::error::private-data" >&2
    exit "$code"
fi
STUB
printf '#!/usr/bin/env bash\nexit 0\n' >"$work/sleep"
chmod +x "$work/docker" "$work/sleep"
export PATH="$work:$PATH"
check() {
    local profile=$1 expected=$2 calls=$3 status=0
    export message=$4 failures=$5 code=$6
    : > "$work/count"
    bash scripts/ci/pull.sh "$profile" >"$work/out" 2>&1 || status=$?
    test "$status" -eq "$expected"
    test "$(wc -l < "$work/count")" -eq "$calls"
    if grep -q private-data "$work/out"; then exit 1; fi
}
check build 0 2 "" 0 1
while read -r image; do grep -Fq "=$image" Dockerfile; done < "$work/count"
check prometheus 0 3 'TLS handshake timeout' 2 1
grep -Fq "$(head -1 "$work/count")" scripts/uptime/check.sh
grep -Fq "$(head -1 "$work/count")" .github/workflows/wal.yml
check wal 0 2 '503 service unavailable' 1 1
grep -Fq "$(head -1 "$work/count")" scripts/wal/drill.sh
check build 1 3 '429 Too Many Requests' 4 1
grep -q 'rate-limit' "$work/out"
check build 124 3 "" 3 124
check wal 1 3 'connection reset by peer' 3 1
check wal 1 1 'unauthorized' 2 1
check wal 1 1 'manifest unknown' 2 1
check wal 125 1 'unknown problem' 2 125
check unknown 2 0 "" 0 1
echo 'Docker pull checks passed'
