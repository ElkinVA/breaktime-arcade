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
source "$(dirname "$0")/images.env"
case "${1:-}" in
    prometheus)
        pull_image "$BA_TEST_PROM"
        ;;
    wal)
        pull_image "$BA_TEST_DB"
        pull_image "$BA_TEST_PYTHON"
        ;;
    build|quality)
        # The quality job runs its pinned MinIO binary inside this image too.
        pull_image "$BA_TEST_PYTHON"
        if [[ "$1" == build ]]; then
            pull_image "$BA_TEST_NODE"
            pull_image "$BA_TEST_MAIL"
        else
            pull_image "$BA_TEST_PROM"
        fi
        pull_image "$BA_TEST_NGINX"
        pull_image "$BA_TEST_DB"
        pull_image "$BA_TEST_REDIS"
        # Disposable commands that use short names can reuse these local images.
        docker tag "$BA_TEST_DB" postgres:18
        docker tag "$BA_TEST_REDIS" redis:8-alpine
        ;;
    *) exit 2 ;;
esac
