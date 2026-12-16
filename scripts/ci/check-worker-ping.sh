#!/usr/bin/env bash
# Exercise real Celery control queues, with no host ports or deployment env.
set -euo pipefail

image=${1:-ba/app:ci}
lab="ba-ping-$(openssl rand -hex 6)"
network=
worker=
broker=
cleanup() {
    if [[ -n "$broker" ]]; then docker unpause "$broker" >/dev/null 2>&1 || true; fi
    if [[ -n "$worker" ]]; then docker stop -t 5 "$worker" >/dev/null; fi
    if [[ -n "$broker" ]]; then docker stop -t 5 "$broker" >/dev/null; fi
    if [[ -n "$network" ]]; then docker network rm "$network" >/dev/null; fi
}
trap cleanup EXIT

start_worker() {
    worker=$(docker run --rm --pull never --network "$network" -d --hostname "$host" \
        --entrypoint celery -e DJANGO_SECRET_KEY=fixture-only \
        -e DJANGO_SETTINGS_MODULE=config.settings.dev -e "CELERY_BROKER_URL=$url" \
        "$image" -A config worker --pool solo -n "$role@%h" -Q "$role" \
        --without-gossip --without-mingle -l WARNING)
}

probe() {
    # The probe must work without importing Django settings or application code.
    docker run --rm --pull never --network "$network" --hostname "$1" \
        --entrypoint timeout -e DJANGO_SETTINGS_MODULE=unused.settings \
        -e "CELERY_BROKER_URL=$url" "$image" -k 2 20 python -I /app/config/worker_ping.py "$role"
}

expect_ready() {
    for attempt in 1 2 3; do
        if probe "$host"; then return 0; fi
        sleep 1
    done
    echo "$role did not answer its own ping" >&2
    return 1
}

for role in celery zip; do
    network=$(docker network create --internal "$lab-$role")
    broker=$(docker run --rm --pull never --network "$network" --network-alias cache -d redis:8-alpine)
    host="test-$role"
    url="redis://cache:6379/0"
    start_worker
    expect_ready
    code=0
    probe "another-$role" || code=$?
    test "$code" = 1
    docker stop -t 5 "$worker" >/dev/null
    worker=
    code=0
    probe "$host" || code=$?
    test "$code" = 1
    start_worker
    expect_ready
    echo "$role: correct destination, wrong destination, stopped and restarted worker OK"
    if [[ "$role" == celery ]]; then
        docker pause "$broker" >/dev/null
        code=0
        probe "$host" || code=$?
        docker unpause "$broker" >/dev/null
        [[ "$code" == 1 || "$code" == 124 ]]
        expect_ready
        echo "Stalled broker and recovery OK (exit $code during stall)"
    fi
    cleanup
    network= worker= broker=
done
