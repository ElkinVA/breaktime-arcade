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
id=$(drill ps -q prometheus)
bash ../check.sh "$id"
drill stop -t 5 prometheus
if bash ../check.sh "$id"; then
    echo "Stopped Prometheus incorrectly passed the host check" >&2
    exit 1
fi
drill up --detach --wait --wait-timeout 90 prometheus
bash ../check.sh "$(drill ps -q prometheus)"
