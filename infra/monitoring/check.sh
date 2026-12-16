#!/usr/bin/env bash
# For an independent host check. Docker health alone can be stale while paused.
set -euo pipefail
id=${1:?provide the Prometheus container name or ID}
state=$(timeout 10 docker inspect --type container --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$id")
if [[ "$state" != 'running healthy' ]]; then
    echo "Prometheus unavailable ($state)" >&2
    exit 1
fi
timeout 10 docker exec "$id" /bin/sh /etc/prometheus/check-evaluation.sh
