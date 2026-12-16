#!/usr/bin/env bash
# Disposable integration drill. Run from the repository root in the project venv.
set -euo pipefail
umask 077
for tool in docker openssl python pg_dump pg_restore psql gpg curl; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done

scratch=$(mktemp -d /tmp/ba-drill.XXXXXXXXXX)
containers=()
cleanup() {
    rm -rf -- "$scratch"
    if (( ${#containers[@]} )); then
        docker stop -t 5 "${containers[@]}" >/dev/null
    fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
port() { docker port "$1" "$2/tcp" | cut -d: -f2; }

password=$(openssl rand -hex 24)
redis_password=$(openssl rand -hex 24)
secret=$(openssl rand -hex 24)
db=$(docker run --rm -d -p 127.0.0.1::5432 -e POSTGRES_DB=ba -e POSTGRES_USER=ba \
    -e POSTGRES_PASSWORD="$password" postgres:18)
containers+=("$db")
cache=$(docker run --rm -d -p 127.0.0.1::6379 redis:8-alpine redis-server --requirepass "$redis_password")
containers+=("$cache")
# CI builds the server from source. Local drills retain the original cached fixture.
if [[ -n ${BA_TEST_MINIO:-} ]]; then
    minio=(--mount "type=bind,src=$BA_TEST_MINIO,dst=/tmp/minio,readonly"
           --entrypoint /tmp/minio "${BA_TEST_PYTHON:?}")
else
    minio=(--entrypoint /opt/bitnami/minio/bin/minio
           bitnamilegacy/minio@sha256:953d489a81cc4de7975f90e07202189c4325da39b0b92470b6a13c7ea99e36cd)
fi
store=$(docker run --rm -d -p 127.0.0.1::9000 --tmpfs /data:rw,size=512m,mode=1777 \
    -e MINIO_ROOT_USER=localstorage -e MINIO_ROOT_PASSWORD="$secret" \
    "${minio[@]}" server /data --console-address ':9001')
containers+=("$store")

endpoint="http://127.0.0.1:$(port "$store" 9000)"
redis="redis://:$redis_password@127.0.0.1:$(port "$cache" 6379)"
curl -fs --retry 15 --retry-all-errors --retry-delay 1 --max-time 2 "$endpoint/minio/health/ready"
for attempt in {1..30}; do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U ba -d ba >/dev/null; then break; fi
    sleep 1
done
docker exec "$db" pg_isready -h 127.0.0.1 -U ba -d ba
docker exec -e REDISCLI_AUTH="$redis_password" "$cache" redis-cli ping | grep -qx PONG

env -i PATH="$PATH" HOME="$scratch" TMPDIR="$scratch" DJANGO_SETTINGS_MODULE=config.settings.dev \
    DJANGO_SECRET_KEY=local-drill DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
    DATABASE_URL="postgres://ba:$password@127.0.0.1:$(port "$db" 5432)/ba" \
    REDIS_CACHE_URL="$redis/1" REDIS_BROKER_URL="$redis/2" CELERY_BROKER_URL="$redis/2" \
    REDIS_THROTTLE_URL="$redis/3" CELERY_ZIP_BROKER_URL="$redis/4" \
    BA_DISPOSABLE_MINIO=1 BA_TEST_S3_ENDPOINT="$endpoint" BA_TEST_S3_ACCESS_KEY=localstorage BA_TEST_S3_SECRET_KEY="$secret" \
    python -m pytest -o addopts=--strict-markers -v --tb=short tests/integration/test_backup_minio.py
