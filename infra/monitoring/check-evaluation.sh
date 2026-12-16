#!/bin/sh
# Run inside the pinned Prometheus image. An empty result also has exit code 0.
set -eu
url=http://127.0.0.1:9090
/bin/promtool check ready --url="$url"
result=$(/bin/promtool query instant -o json "$url" \
    'ba_monitoring_last_evaluation_timestamp_seconds > time() - 120')
if ! printf '%s\n' "$result" | grep -q '"ba_monitoring_last_evaluation_timestamp_seconds"'; then
    echo 'Missing or stale monitoring rule evaluation' >&2
    exit 1
fi
