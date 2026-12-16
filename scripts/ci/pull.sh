#!/usr/bin/env bash
# Fetch only public test dependencies. Never re-run tests on a pull error.
set -euo pipefail

pull_image() {
    local image=$1 log attempt reason status retry
    log=$(mktemp)
    for attempt in 1 2 3; do
        if timeout 100 docker pull "$image" >"$log" 2>&1; then
            rm -f "$log"
            return 0
        else
            status=$?
        fi
        retry=1
        if grep -Eiq 'unauthorized|access denied|denied:|forbidden|(^|[^0-9])(401|403)([^0-9]|$)' "$log"; then
            reason=denied
            retry=0
        elif grep -Eiq 'manifest unknown|manifest.*not found|no matching manifest|not found: manifest' "$log"; then
            reason=manifest
            retry=0
        elif grep -Eiq 'too many requests|toomanyrequests|rate limit|(^|[^0-9])429([^0-9]|$)' "$log"; then
            reason=rate-limit
        elif grep -Eiq '(^|[^0-9])(500|502|503|504)([^0-9]|$)|bad gateway|service unavailable' "$log"; then
            reason=server
        elif (( status == 124 )) || grep -Eiq 'timeout|deadline exceeded|timed out' "$log"; then
            reason=timeout
        elif grep -Eiq 'temporary failure in name resolution|no such host|connection (reset|refused)|unexpected EOF|network is unreachable' "$log"; then
            reason=network
        else
            reason=other
            retry=0
        fi
        if (( retry == 0 || attempt == 3 )); then
            rm -f "$log"
            echo "::error title=Docker pull::$image ($reason, exit $status, attempt $attempt)"
            return "$status"
        fi
        echo "::warning title=Docker pull::$image ($reason, retry $attempt)"
        sleep "$((attempt * 15))"
    done
}

# One argument per invocation. Keep remote errors and arbitrary image names out
# of annotations, including command-like strings supplied by a registry.
case "${1:-}" in
    prometheus)
        pull_image prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996
        ;;
    wal)
        pull_image postgres:18@sha256:b9f6b8ff03b62f3cfd9d9ba3fe56226a9991c79d3fb46fd46536263bf02be553
        ;;
    build)
        pull_image python:3.14-slim-bookworm
        pull_image node:22-bookworm-slim
        ;;
    *) exit 2 ;;
esac
