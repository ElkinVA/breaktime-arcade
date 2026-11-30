#!/usr/bin/env bash
# production.sh — production configuration and lifecycle wrapper (§2.5, §2.20).
#
# Usage:
#   ./infra/scripts/production.sh config       # render nginx + compose validation
#   ./infra/scripts/production.sh check-nginx  # nginx -t with the operator certs
#   ./infra/scripts/production.sh check-env    # strict Django production check
#   ./infra/scripts/production.sh build        # build the pinned app image
#   ./infra/scripts/production.sh up           # validate, render, start, probe
#   ./infra/scripts/production.sh down         # stop; persistent volumes remain
#   ./infra/scripts/production.sh status
#   ./infra/scripts/production.sh logs
#   ./infra/scripts/production.sh url
#
# The environment file defaults to .env.prod and may be overridden with
# PROD_ENV_FILE. The file is parsed as data (not sourced as shell code).
set -euo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

PROJECT="ba-prod"
ENV_FILE="${PROD_ENV_FILE:-.env.prod}"
COMPOSE=(docker compose -p "$PROJECT" -f compose.yml -f compose.prod.yml --env-file "$ENV_FILE")
NGINX_IMAGE="nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
RENDER_OUT="infra/nginx/prod.conf"

usage() {
    sed -n '3,16p' "$0" >&2
    exit 2
}

require_env_file() {
    if [ ! -f "$ENV_FILE" ]; then
        echo "FAIL: $ENV_FILE отсутствует. Скопируйте .env.prod.example и заполните." >&2
        exit 1
    fi
}

# Parse KEY=VALUE as data; never execute env-file content.
load_env() {
    require_env_file
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            ""|\#*) continue ;;
        esac
        case "$line" in
            *=*) ;;
            *) echo "FAIL: invalid line in $ENV_FILE: $line" >&2; exit 1 ;;
        esac
        key="${line%%=*}"
        value="${line#*=}"
        case "$value" in
            \"*\") value="${value#\"}"; value="${value%\"}" ;;
            \'*\') value="${value#\'}"; value="${value%\'}" ;;
        esac
        case "$key" in
            [A-Za-z_][A-Za-z0-9_]*) ;;
            *) echo "FAIL: invalid key in $ENV_FILE: $key" >&2; exit 1 ;;
        esac
        export "$key=$value"
    done < "$ENV_FILE"
}

require_value() {
    local key="$1"
    if [ -z "${!key:-}" ]; then
        echo "FAIL: $key is required in $ENV_FILE" >&2
        exit 1
    fi
}

validate_env() {
    local mode="${1:-strict}"
    for key in \
        APP_ENV_FILE DJANGO_SETTINGS_MODULE DJANGO_SECRET_KEY DJANGO_ALLOWED_HOSTS \
        PORTAL_ORIGIN PROD_DOMAIN GAMES_DOMAIN BA_GAMES_FRAME_SRC CSRF_TRUSTED_ORIGINS \
        PROXY_SUBNET TRUSTED_PROXY_IPS POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD \
        DATABASE_URL REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL \
        REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL EMAIL_HOST DEFAULT_FROM_EMAIL \
        TLS_CERT_DIR SSL_CERT SSL_KEY GAMES_SSL_CERT GAMES_SSL_KEY \
        IMAGE_TAG UV_VERSION; do
        require_value "$key"
    done

    if [ "${DEBUG:-False}" != "False" ] && [ "${DEBUG:-False}" != "false" ]; then
        echo "FAIL: DEBUG must be False for production" >&2
        exit 1
    fi
    if [ "${#DJANGO_SECRET_KEY}" -lt 50 ]; then
        echo "FAIL: DJANGO_SECRET_KEY must be at least 50 characters" >&2
        exit 1
    fi
    if [ "${#POSTGRES_PASSWORD}" -lt 12 ]; then
        echo "FAIL: POSTGRES_PASSWORD must be at least 12 characters" >&2
        exit 1
    fi
    if [ "$TRUSTED_PROXY_IPS" != "$PROXY_SUBNET" ]; then
        echo "FAIL: TRUSTED_PROXY_IPS must equal PROXY_SUBNET" >&2
        exit 1
    fi
    if [ "$IMAGE_TAG" = "dev" ] || [ "$IMAGE_TAG" = "latest" ]; then
        echo "FAIL: IMAGE_TAG must be an explicit release tag" >&2
        exit 1
    fi
    case "$POSTGRES_PASSWORD$IMAGE_TAG" in
        *"<"*|change*|replace*)
            echo "FAIL: replace placeholder POSTGRES_PASSWORD/IMAGE_TAG before production start" >&2
            exit 1
            ;;
    esac
    if [ "$mode" = "strict" ]; then
        case "$PROD_DOMAIN $GAMES_DOMAIN $PORTAL_ORIGIN" in
            *example.com*|*example.net*|*localhost*|*.test*)
                echo "FAIL: replace placeholder domains before production start" >&2
                exit 1
                ;;
        esac
    fi
}

render_nginx() {
    python3 infra/scripts/render_prod_nginx.py \
        --template infra/nginx/prod.conf.j2 --output "$RENDER_OUT"
}

require_cert() {
    local container_path="$1"
    local rel="${container_path#/etc/nginx/certs/}"
    local host_path="$TLS_CERT_DIR/$rel"
    if [ ! -r "$host_path" ]; then
        echo "FAIL: certificate file missing or unreadable: $host_path" >&2
        exit 1
    fi
}

verify_ports() {
    local config_json
    config_json="$(mktemp)"
    "${COMPOSE[@]}" config --format json > "$config_json"
    python3 - "$config_json" "${PROD_HTTP_PORT:-80}" "${PROD_HTTPS_PORT:-443}" <<'PY'
import json
import sys

path, http_port, https_port = sys.argv[1], sys.argv[2], sys.argv[3]
services = json.load(open(path))["services"]
private = ("db", "redis-cache", "redis-broker", "redis-zip", "redis-throttle")
problems = []
for name in private:
    if services.get(name, {}).get("ports"):
        problems.append(f"{name} publishes ports")
for name in ("web", "worker", "beat", "zip-worker", "browser-autotest"):
    if services.get(name, {}).get("ports"):
        problems.append(f"{name} publishes ports")
if any(service.get("network_mode") == "host" for service in services.values()):
    problems.append("network_mode: host is forbidden")
nginx_ports = services.get("nginx", {}).get("ports") or []
published = sorted(str(port.get("published")) for port in nginx_ports)
targets = sorted(str(port.get("target")) for port in nginx_ports)
if published != sorted([http_port, https_port]):
    problems.append(f"nginx published ports must be {sorted([http_port, https_port])}, got {published}")
if targets != ["8080", "8443"]:
    problems.append(f"nginx targets must be 8080 and 8443, got {targets}")
nginx_networks = set((services.get("nginx", {}).get("networks") or {}).keys())
if nginx_networks != {"edge", "proxy", "autotestnet"}:
    problems.append(f"nginx networks must be edge/proxy/autotestnet, got {sorted(nginx_networks)}")
web_networks = set((services.get("web", {}).get("networks") or {}).keys())
if not {"internal", "edge", "proxy", "autotestnet"} <= web_networks:
    problems.append(f"web networks are incomplete: {sorted(web_networks)}")
if problems:
    raise SystemExit("production compose port check failed:\n- " + "\n- ".join(problems))
print("ports: private services unpublished; nginx exposes only HTTP/HTTPS")
PY
    rm -f "$config_json"
}

cmd_config() {
    load_env
    validate_env config
    render_nginx
    "${COMPOSE[@]}" config --quiet
    verify_ports
    echo "config: compose and nginx rendering are valid"
}

cmd_check_nginx() {
    load_env
    validate_env config
    render_nginx
    for path in "$SSL_CERT" "$SSL_KEY" "$GAMES_SSL_CERT" "$GAMES_SSL_KEY"; do
        require_cert "$path"
    done
    local cert_dir="$TLS_CERT_DIR"
    case "$cert_dir" in
        /*) ;;
        *) cert_dir="$PWD/$cert_dir" ;;
    esac
    docker run --rm --add-host web:127.0.0.1 \
        -v "$PWD/$RENDER_OUT:/etc/nginx/nginx.conf:ro" \
        -v "$cert_dir:/etc/nginx/certs:ro" \
        --entrypoint nginx "$NGINX_IMAGE" -t
}

cmd_check_env() {
    load_env
    validate_env strict
    "${COMPOSE[@]}" run --rm --no-deps --entrypoint python web manage.py check --deploy
}

cmd_up() {
    load_env
    validate_env strict
    render_nginx
    for path in "$SSL_CERT" "$SSL_KEY" "$GAMES_SSL_CERT" "$GAMES_SSL_KEY"; do
        require_cert "$path"
    done
    cmd_check_nginx
    cmd_check_env
    "${COMPOSE[@]}" --profile beat up -d --wait --wait-timeout 300
    local port="${PROD_HTTPS_PORT:-443}"
    local suffix=""
    [ "$port" = "443" ] || suffix=":$port"
    local base="https://${PROD_DOMAIN}${suffix}"
    curl -fsSk --resolve "${PROD_DOMAIN}:${port}:127.0.0.1" "$base/healthz" >/dev/null
    curl -fsSk --resolve "${PROD_DOMAIN}:${port}:127.0.0.1" "$base/readyz" >/dev/null
    echo "production stack is healthy: $base/"
}

cmd_build() {
    load_env
    validate_env strict
    "${COMPOSE[@]}" build
}

cmd_down() {
    load_env
    "${COMPOSE[@]}" --profile beat down
    echo "production stack stopped; persistent volumes were not removed"
}

cmd_status() {
    load_env
    "${COMPOSE[@]}" --profile beat ps
}

cmd_logs() {
    load_env
    "${COMPOSE[@]}" logs -f --tail=100 web nginx worker beat zip-worker
}

cmd_url() {
    load_env
    local port="${PROD_HTTPS_PORT:-443}"
    local suffix=""
    [ "$port" = "443" ] || suffix=":$port"
    echo "https://${PROD_DOMAIN}${suffix}/"
}

case "${1:-}" in
    config)      cmd_config ;;
    check-nginx) cmd_check_nginx ;;
    check-env)   cmd_check_env ;;
    build)       cmd_build ;;
    up)          cmd_up ;;
    down)        cmd_down ;;
    status)      cmd_status ;;
    logs)        cmd_logs ;;
    url)         cmd_url ;;
    *)           usage ;;
esac
