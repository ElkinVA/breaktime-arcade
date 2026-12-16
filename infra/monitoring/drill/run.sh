#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
project="ba-drill-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
drill() {
    docker compose --env-file /dev/null -p "$project" -f compose.yml "$@"
}
trap 'drill down --volumes --timeout 5' EXIT
drill up --detach --wait --wait-timeout 90
drill exec -T -w /etc/prometheus prometheus promtool test rules alerts.test.yml
drill exec -T fixture python /check.py
