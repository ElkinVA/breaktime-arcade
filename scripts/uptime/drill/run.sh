#!/usr/bin/env bash
# No .env file, host ports or real email. Keep the 150s stale rule at its real duration.
set -euo pipefail
cd "$(dirname "$0")"
project="skipster-uptime-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
DRILL_CERTS=$(mktemp -d)
export DRILL_CERTS
drill() {
    docker compose --env-file /dev/null -p "$project" -f compose.yml "$@"
}
exercise() {
    drill exec -T observer python -B -m drill.exercise "$@"
}
cleanup() {
    result=$?
    if (( result != 0 )); then
        drill logs --tail=10 origin prometheus router >&2 || true
    fi
    drill down --volumes --timeout 3 || result=1
    rm -f -- "$DRILL_CERTS/site.key" "$DRILL_CERTS/site.crt"
    rmdir "$DRILL_CERTS"
    exit "$result"
}
trap cleanup EXIT
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=portal.test \
    -addext "subjectAltName=DNS:portal.test,DNS:play.games.test" \
    -keyout "$DRILL_CERTS/site.key" -out "$DRILL_CERTS/site.crt" 2>/dev/null
# Parent stays 0700. The non-root fixture mounts the individual files read-only.
chmod 644 "$DRILL_CERTS/site.key" "$DRILL_CERTS/site.crt"
drill up -d --wait origin observer primary reserve router
exercise start
drill up -d --wait prometheus
exercise ready
drill stop -t 2 origin
exercise outage
drill start origin
exercise restart
drill stop -t 2 primary
exercise stale
drill logs --no-log-prefix router | grep -Ei 'primary:1025|lookup primary' > /dev/null || {
    echo 'Primary delivery failure was not observed' >&2
    exit 1
}
echo 'Primary delivery failure observed while reserve was available'
exercise resume
