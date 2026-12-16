#!/usr/bin/env bash
# Shared production release/rollback helpers.
#
# Sourced by release.sh and rollback.sh. The environment file is parsed as
# data and never sourced. All operator-specific values come from .env.production
# or explicit test/operator overrides; no production value is embedded here.

PROJECT="${PROD_COMPOSE_PROJECT:-breaktime-arcade-prod}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${BA_REPO_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
cd "$REPO_ROOT"

ENV_FILE="${PROD_ENV_FILE:-.env.production}"
if [[ "$ENV_FILE" != /* ]]; then
    ENV_FILE="$REPO_ROOT/$ENV_FILE"
fi
STATE_DIR="${RELEASE_STATE_DIR:-/var/lib/breaktime-arcade/releases}"
RENDER_PATH="${PROD_NGINX_RENDER_PATH:-$REPO_ROOT/infra/nginx/prod.conf}"
DOCKER_BIN="${DOCKER_BIN:-docker}"
GIT_BIN="${GIT_BIN:-git}"
CURL_BIN="${CURL_BIN:-curl}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
OPENSSL_BIN="${OPENSSL_BIN:-openssl}"
NGINX_IMAGE="nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
STATE_FILE="$STATE_DIR/releases.log"
PENDING_FILE="$STATE_DIR/pending-release"
LOCK_FILE="$STATE_DIR/release.lock"
declare -A ENV_FROM_FILE=()

die() {
    printf 'FAIL: %s\n' "$*" >&2
    exit 1
}

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

compose() {
    "$DOCKER_BIN" compose -p "$PROJECT" -f "$REPO_ROOT/compose.yml" \
        -f "$REPO_ROOT/compose.prod.yml" --env-file "$ENV_FILE" "$@"
}

validate_compose_version() {
    require_cmd "$DOCKER_BIN"
    local version major minor rest
    version="$("$DOCKER_BIN" compose version --short 2>/dev/null)" \
        || die "cannot determine docker compose version"
    version="${version#v}"
    [[ "$version" =~ ^[0-9]+\.[0-9]+ ]] || die "invalid docker compose version: $version"
    major="${version%%.*}"
    rest="${version#*.}"
    minor="${rest%%.*}"
    if (( major < 2 || (major == 2 && minor < 24) )); then
        die "Docker Compose >= 2.24 is required for the !override merge tag"
    fi
}

parse_env_file() {
    [[ -f "$ENV_FILE" ]] || die "$ENV_FILE is missing; copy .env.production.example and fill it"
    [[ -r "$ENV_FILE" ]] || die "$ENV_FILE is not readable"
    local mode
    mode="$(stat -c '%a' "$ENV_FILE" 2>/dev/null || true)"
    if [[ -n "$mode" ]] && (( (8#$mode & 077) != 0 )); then
        die "$ENV_FILE must not be group/world readable (chmod 600)"
    fi

    local line key value seen=""
    while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%$'\r'}"
        if [[ -z "$line" || "$line" == \#* ]]; then
            continue
        fi
        [[ "$line" == *=* ]] || die "invalid line in $ENV_FILE (expected KEY=VALUE)"
        key="${line%%=*}"
        value="${line#*=}"
        [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || die "invalid key in $ENV_FILE: $key"
        case " $seen " in
            *" $key "*) die "duplicate key in $ENV_FILE: $key" ;;
        esac
        seen="$seen $key"
        case "$value" in
            \"*\") value="${value#\"}"; value="${value%\"}" ;;
            \'*\') value="${value#\'}"; value="${value%\'}" ;;
        esac
        export "$key=$value"
        ENV_FROM_FILE["$key"]=1
    done < "$ENV_FILE"

    export PROD_ENV_FILE="$ENV_FILE"
}

require_env() {
    local name
    for name in "$@"; do
        [[ -n "${ENV_FROM_FILE[$name]:-}" ]] \
            || die "required production variable must be set in $ENV_FILE: $name"
        [[ -n "${!name:-}" ]] || die "required production variable is empty: $name"
    done
}

reject_placeholder() {
    local name="$1" value="${!1:-}"
    case "$value" in
        *"<"*|*">"*|*CHANGE_ME*|*change-me*|*REPLACE_ME*|*replace-me*|*example.com*|*example.net*|*example.org*|*TODO*)
            die "$name still contains a template placeholder"
            ;;
    esac
}

validate_domain() {
    local name="$1" value="${!1:-}"
    [[ "$value" == "${value,,}" ]] || die "$name must be lowercase"
    [[ "$value" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9]([a-z0-9-]*[a-z0-9])?$ ]] \
        || die "$name is not a valid production domain"
    case "$value" in
        *.test|*.local|localhost|127.*|*..*) die "$name uses a dev/test/local address" ;;
    esac
}

is_true() {
    case "${1,,}" in
        1|true|yes|on) return 0 ;;
        *) return 1 ;;
    esac
}

validate_backup_contract() {
    # Mirrors config/settings/backup_validation.py (PR #4). Values are never
    # printed; diagnostics name only the variable.
    require_env \
        BACKUP_ENCRYPTION_REQUIRED BACKUP_UPLOAD_REQUIRED \
        BACKUP_REQUIRE_RESTORE_VERIFICATION BA_BACKUP_CHECK_ENABLED \
        BACKUP_TARGET_URI BACKUP_KEY_ID S3_ENDPOINT S3_ACCESS_KEY S3_SECRET_KEY

    local flag key_id passphrase passphrase_file passphrase_host_file mode
    local container_passphrase_file="/run/backup-secret/backup_passphrase"
    for flag in BACKUP_ENCRYPTION_REQUIRED BACKUP_UPLOAD_REQUIRED \
        BACKUP_REQUIRE_RESTORE_VERIFICATION BA_BACKUP_CHECK_ENABLED; do
        is_true "${!flag:-}" || die "$flag must be True in production"
    done
    is_true "$BACKUP_ENCRYPTION_REQUIRED" \
        || die "BACKUP_ENCRYPTION_REQUIRED must be True in production"
    is_true "$BACKUP_UPLOAD_REQUIRED" \
        || die "BACKUP_UPLOAD_REQUIRED must be True in production"
    is_true "$BACKUP_REQUIRE_RESTORE_VERIFICATION" \
        || die "BACKUP_REQUIRE_RESTORE_VERIFICATION must be True in production"
    is_true "$BA_BACKUP_CHECK_ENABLED" \
        || die "BA_BACKUP_CHECK_ENABLED must be True in production"

    reject_placeholder BACKUP_TARGET_URI
    "$PYTHON_BIN" - "$BACKUP_TARGET_URI" <<'PY' || die "BACKUP_TARGET_URI must be a credential-free s3://bucket/prefix URI"
import sys
from urllib.parse import urlparse
uri = urlparse(sys.argv[1].strip())
if (
    uri.scheme != "s3"
    or not uri.netloc
    or uri.username
    or uri.password
    or uri.query
    or uri.fragment
):
    raise SystemExit(1)
PY

    key_id="${BACKUP_KEY_ID}"
    [[ "$key_id" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$ ]] \
        || die "BACKUP_KEY_ID contains invalid characters"

    passphrase="${BACKUP_PASSPHRASE:-}"
    passphrase_file="${BACKUP_PASSPHRASE_FILE:-}"
    passphrase_host_file="${BACKUP_PASSPHRASE_HOST_FILE:-}"
    if [[ -n "$passphrase" ]]; then
        reject_placeholder BACKUP_PASSPHRASE
        (( ${#passphrase} >= 16 && ${#passphrase} <= 1024 )) \
            || die "BACKUP_PASSPHRASE must contain 16..1024 characters"
    fi
    if [[ -n "$passphrase" && -n "$passphrase_file" ]]; then
        die "BACKUP_PASSPHRASE and BACKUP_PASSPHRASE_FILE are mutually exclusive"
    fi
    if [[ -n "$passphrase_file" ]]; then
        reject_placeholder BACKUP_PASSPHRASE_FILE
        [[ "$passphrase_file" == "$container_passphrase_file" ]] \
            || die "BACKUP_PASSPHRASE_FILE must be $container_passphrase_file in production"
        [[ -n "$passphrase_host_file" ]] \
            || die "BACKUP_PASSPHRASE_HOST_FILE is required when BACKUP_PASSPHRASE_FILE is set"
        reject_placeholder BACKUP_PASSPHRASE_HOST_FILE
        [[ "$passphrase_host_file" == /* ]] \
            || die "BACKUP_PASSPHRASE_HOST_FILE must be an absolute host path"
        [[ ! -L "$passphrase_host_file" ]] \
            || die "BACKUP_PASSPHRASE_HOST_FILE must not be a symlink"
        [[ -f "$passphrase_host_file" && -r "$passphrase_host_file" ]] \
            || die "BACKUP_PASSPHRASE_HOST_FILE must be a readable regular file"
        [[ -s "$passphrase_host_file" ]] \
            || die "BACKUP_PASSPHRASE_HOST_FILE must not be empty"
        local file_size
        file_size="$(stat -c '%s' "$passphrase_host_file" 2>/dev/null || true)"
        [[ -n "$file_size" ]] || die "cannot inspect BACKUP_PASSPHRASE_HOST_FILE size"
        (( file_size >= 16 && file_size <= 1025 )) \
            || die "BACKUP_PASSPHRASE_HOST_FILE size is outside the allowed range"
        mode="$(stat -c '%a' "$passphrase_host_file" 2>/dev/null || true)"
        [[ -n "$mode" ]] || die "cannot inspect BACKUP_PASSPHRASE_HOST_FILE permissions"
        (( (8#$mode & 077) == 0 )) \
            || die "BACKUP_PASSPHRASE_HOST_FILE must have mode 0600 or stricter"
    elif [[ -n "$passphrase_host_file" ]]; then
        die "BACKUP_PASSPHRASE_HOST_FILE requires BACKUP_PASSPHRASE_FILE=$container_passphrase_file"
    fi
    [[ -n "$passphrase" || -n "$passphrase_file" ]] \
        || die "BACKUP_PASSPHRASE or BACKUP_PASSPHRASE_FILE is required"

    reject_placeholder S3_ENDPOINT
    [[ "${S3_ENDPOINT,,}" == https://* ]] \
        || die "S3_ENDPOINT must use HTTPS in production"
    [[ "$S3_ENDPOINT" != *"@"* && "$S3_ENDPOINT" != *"?"* && "$S3_ENDPOINT" != *"#"* ]] \
        || die "S3_ENDPOINT must not contain credentials or query/fragment"
    reject_placeholder S3_ACCESS_KEY
    reject_placeholder S3_SECRET_KEY
    if [[ -n "${S3_ACCESS_KEY:-}" ]]; then
        reject_placeholder S3_ACCESS_KEY
        [[ -n "${S3_SECRET_KEY:-}" ]] \
            || die "S3_SECRET_KEY is required when S3_ACCESS_KEY is set"
    elif [[ -n "${S3_SECRET_KEY:-}" ]]; then
        die "S3_ACCESS_KEY is required when S3_SECRET_KEY is set"
    fi
    if [[ -n "${S3_SECRET_KEY:-}" ]]; then
        reject_placeholder S3_SECRET_KEY
    fi
    if [[ -n "${S3_MAX_SINGLE_PUT_BYTES:-}" ]]; then
        [[ "$S3_MAX_SINGLE_PUT_BYTES" =~ ^[1-9][0-9]*$ ]] \
            || die "S3_MAX_SINGLE_PUT_BYTES must be a positive integer"
        (( ${#S3_MAX_SINGLE_PUT_BYTES} <= 10 )) \
            || die "S3_MAX_SINGLE_PUT_BYTES is out of range"
        (( S3_MAX_SINGLE_PUT_BYTES <= 5000000000 )) \
            || die "S3_MAX_SINGLE_PUT_BYTES must not exceed 5000000000 bytes (5 GB)"
    fi
}

validate_browser_publish_contract() {
    # Production defaults to the browser gate, but an operator-set false value
    # must not silently disable a required publication invariant.
    local flag
    for flag in BROWSER_AUTOTEST_ENABLED PUBLISH_REQUIRE_BROWSER_AUTOTEST; do
        if [[ -n "${!flag:-}" ]]; then
            is_true "${!flag}" || die "$flag must be True in production"
        fi
    done
    if [[ -n "${BROWSER_AUTOTEST_INSECURE_TLS:-}" ]] \
        && is_true "$BROWSER_AUTOTEST_INSECURE_TLS"; then
        die "BROWSER_AUTOTEST_INSECURE_TLS must be False in production"
    fi
    if [[ -n "${BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS:-}" ]]; then
        [[ "$BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS" =~ ^[0-9]+$ ]] \
            || die "BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS must be a positive integer"
        (( BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS > 0 )) \
            || die "BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS must be positive"
    fi
}

validate_release_env() {
    require_env \
        DJANGO_SETTINGS_MODULE DEBUG DJANGO_SECRET_KEY DJANGO_ALLOWED_HOSTS \
        ADMIN_URL_PREFIX PORTAL_ORIGIN PROD_DOMAIN GAMES_DOMAIN BA_GAMES_FRAME_SRC \
        CSRF_TRUSTED_ORIGINS PROXY_SUBNET TRUSTED_PROXY_IPS PROD_BIND_IP \
        PROD_HTTP_PORT PROD_HTTPS_PORT TLS_CERT_DIR SSL_CERT SSL_KEY \
        GAMES_SSL_CERT GAMES_SSL_KEY POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD \
        DATABASE_URL REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL \
        REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL EMAIL_HOST EMAIL_PORT \
        EMAIL_USE_TLS DEFAULT_FROM_EMAIL TERMS_VERSION PRIVACY_VERSION \
        NICKNAME_HMAC_KEY HIBP_ENABLED BROWSER_AUTOTEST_ENABLED \
        PUBLISH_REQUIRE_BROWSER_AUTOTEST BA_BACKUP_CHECK_ENABLED RELEASE_GIT_REF \
        UV_VERSION PYTHON_IMAGE NODE_IMAGE

    local name
    for name in DJANGO_SETTINGS_MODULE DJANGO_SECRET_KEY DJANGO_ALLOWED_HOSTS \
        ADMIN_URL_PREFIX PORTAL_ORIGIN PROD_DOMAIN GAMES_DOMAIN BA_GAMES_FRAME_SRC \
        CSRF_TRUSTED_ORIGINS PROXY_SUBNET TRUSTED_PROXY_IPS PROD_BIND_IP \
        PROD_HTTP_PORT PROD_HTTPS_PORT TLS_CERT_DIR SSL_CERT SSL_KEY \
        GAMES_SSL_CERT GAMES_SSL_KEY POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD \
        DATABASE_URL REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL \
        REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL EMAIL_HOST EMAIL_PORT \
        EMAIL_USE_TLS DEFAULT_FROM_EMAIL TERMS_VERSION PRIVACY_VERSION \
        NICKNAME_HMAC_KEY HIBP_ENABLED BROWSER_AUTOTEST_ENABLED \
        PUBLISH_REQUIRE_BROWSER_AUTOTEST BA_BACKUP_CHECK_ENABLED RELEASE_GIT_REF \
        UV_VERSION PYTHON_IMAGE NODE_IMAGE; do
        reject_placeholder "$name"
    done

    [[ "$DJANGO_SETTINGS_MODULE" == "config.settings.prod" ]] \
        || die "DJANGO_SETTINGS_MODULE must be config.settings.prod"
    [[ "$DEBUG" == "False" || "$DEBUG" == "false" ]] || die "DEBUG must be False"
    (( ${#DJANGO_SECRET_KEY} >= 50 )) || die "DJANGO_SECRET_KEY must be at least 50 characters"
    (( ${#POSTGRES_PASSWORD} >= 16 )) || die "POSTGRES_PASSWORD must be at least 16 characters"
    (( ${#NICKNAME_HMAC_KEY} >= 32 )) || die "NICKNAME_HMAC_KEY must be at least 32 characters"
    [[ "$ADMIN_URL_PREFIX" != "crm/" ]] || die "ADMIN_URL_PREFIX must not use the default crm/ path"

    validate_domain PROD_DOMAIN
    validate_domain GAMES_DOMAIN
    "$PYTHON_BIN" "$REPO_ROOT/infra/scripts/render_prod_nginx.py" \
        --check-domains "$PROD_DOMAIN" "$GAMES_DOMAIN" || die "invalid portal/game domain pair"
    [[ "$PROD_HTTP_PORT" =~ ^[0-9]+$ && "$PROD_HTTPS_PORT" =~ ^[0-9]+$ ]] \
        || die "PROD_HTTP_PORT and PROD_HTTPS_PORT must be numeric"
    (( PROD_HTTP_PORT >= 1 && PROD_HTTP_PORT <= 65535 )) || die "invalid PROD_HTTP_PORT"
    (( PROD_HTTPS_PORT >= 1 && PROD_HTTPS_PORT <= 65535 )) || die "invalid PROD_HTTPS_PORT"
    [[ "$PROD_HTTP_PORT" != "$PROD_HTTPS_PORT" ]] || die "HTTP and HTTPS ports must differ"

    local origin_suffix="" frame_suffix=""
    if [[ "$PROD_HTTPS_PORT" != "443" ]]; then
        origin_suffix=":$PROD_HTTPS_PORT"
        frame_suffix=":$PROD_HTTPS_PORT"
    fi
    [[ "$PORTAL_ORIGIN" == "https://${PROD_DOMAIN}${origin_suffix}" ]] \
        || die "PORTAL_ORIGIN must be https://PROD_DOMAIN[:PROD_HTTPS_PORT] without a trailing slash"
    [[ "$BA_GAMES_FRAME_SRC" == "https://*.${GAMES_DOMAIN}${frame_suffix}" ]] \
        || die "BA_GAMES_FRAME_SRC must be https://*.GAMES_DOMAIN[:PROD_HTTPS_PORT]"
    case ",$CSRF_TRUSTED_ORIGINS," in
        *",$PORTAL_ORIGIN,"*) ;;
        *) die "CSRF_TRUSTED_ORIGINS must include PORTAL_ORIGIN" ;;
    esac
    case ",$DJANGO_ALLOWED_HOSTS," in
        *",$PROD_DOMAIN,"*) ;;
        *) die "DJANGO_ALLOWED_HOSTS must include PROD_DOMAIN" ;;
    esac
    case ",$DJANGO_ALLOWED_HOSTS," in
        *",127.0.0.1,"*) ;;
        *) die "DJANGO_ALLOWED_HOSTS must include 127.0.0.1 for internal healthchecks" ;;
    esac
    [[ ",$DJANGO_ALLOWED_HOSTS," == *",web,"* ]] \
        || die "DJANGO_ALLOWED_HOSTS must include web for internal healthchecks"

    "$PYTHON_BIN" - "$PROD_BIND_IP" <<'PY' || die "PROD_BIND_IP must be an IPv4 address"
import ipaddress
import sys
ipaddress.IPv4Address(sys.argv[1])
PY
    "$PYTHON_BIN" - "$PROXY_SUBNET" <<'PY' || die "PROXY_SUBNET must be a private IPv4 CIDR"
import ipaddress
import sys
network = ipaddress.ip_network(sys.argv[1], strict=True)
if network.version != 4 or not network.is_private:
    raise SystemExit(1)
PY
    [[ "$TRUSTED_PROXY_IPS" == "$PROXY_SUBNET" ]] \
        || die "TRUSTED_PROXY_IPS must equal PROXY_SUBNET for the supported direct-nginx topology"

    [[ "$TLS_CERT_DIR" == /* ]] || die "TLS_CERT_DIR must be an absolute host path"
    [[ -d "$TLS_CERT_DIR" ]] || die "TLS_CERT_DIR does not exist or is not a directory"
    local cert_var
    for cert_var in SSL_CERT SSL_KEY GAMES_SSL_CERT GAMES_SSL_KEY; do
        [[ "${!cert_var}" =~ ^/etc/nginx/certs/[A-Za-z0-9._/-]+$ ]] \
            || die "$cert_var must be a safe path under /etc/nginx/certs/"
        [[ "${!cert_var}" != *".."* ]] || die "$cert_var must not contain .."
    done

    [[ "$DATABASE_URL" =~ ^postgres(ql)?:// ]] || die "DATABASE_URL must use postgres://"
    local url_var
    for url_var in REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL; do
        [[ "${!url_var}" =~ ^redis:// ]] || die "$url_var must use redis://"
    done

    # Validate exported values without printing addresses or opening a connection.
    "$PYTHON_BIN" - <<'PY' || die "invalid SMTP configuration"
import os
import re
from email.headerregistry import Address
from ipaddress import ip_address


def hostname(value):
    try:
        name = value.encode("idna").decode("ascii")
    except UnicodeError:
        return False
    return len(name) <= 253 and all(
        re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
        for label in name.split(".")
    )


host = os.environ["EMAIL_HOST"]
try:
    ip_address(host)
except ValueError:
    if not hostname(host.removesuffix(".")):
        raise SystemExit("EMAIL_HOST must be a hostname or IP address without a port")

port = os.environ["EMAIL_PORT"]
if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
    raise SystemExit("EMAIL_PORT must be in 1..65535")

sender = os.environ["DEFAULT_FROM_EMAIL"]
try:
    addr = Address(addr_spec=sender)
    valid = addr.username and addr.addr_spec == sender and hostname(addr.domain)
except Exception:
    # The stdlib parser raises several exception types for malformed input.
    valid = False
if not valid:
    raise SystemExit("DEFAULT_FROM_EMAIL must be one mailbox address")
PY
    if [[ -n "${EMAIL_USER:-}" ]]; then
        reject_placeholder EMAIL_USER
    fi
    if [[ -n "${EMAIL_PASSWORD:-}" ]]; then
        reject_placeholder EMAIL_PASSWORD
    fi
    if [[ -n "${EMAIL_USER:-}" && -z "${EMAIL_PASSWORD:-}" ]]; then
        die "EMAIL_PASSWORD is required when EMAIL_USER is set"
    fi
    if [[ -z "${EMAIL_USER:-}" && -n "${EMAIL_PASSWORD:-}" ]]; then
        die "EMAIL_USER is required when EMAIL_PASSWORD is set"
    fi
    case "${EMAIL_USE_TLS,,}" in
        1|true|yes|on) ;;
        *) die "EMAIL_USE_TLS must be True for the SMTP TLS production path" ;;
    esac
    case "${HIBP_ENABLED,,}" in
        1|true|yes|on) ;;
        *) die "HIBP_ENABLED must stay enabled in production" ;;
    esac
    case "${BA_BACKUP_CHECK_ENABLED,,}" in
        1|true|yes|on|0|false|no|off) ;;
        *) die "BA_BACKUP_CHECK_ENABLED must be an explicit True/False value" ;;
    esac

    local legal_var
    for legal_var in TERMS_VERSION PRIVACY_VERSION; do
        [[ "${!legal_var}" != "draft" ]] || die "$legal_var must be a published version, not draft"
        [[ "${!legal_var}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$ ]] \
            || die "$legal_var has an invalid version label"
    done

    [[ "$PYTHON_IMAGE" == *"@sha256:"* ]] || die "PYTHON_IMAGE must be digest-pinned"
    [[ "$NODE_IMAGE" == *"@sha256:"* ]] || die "NODE_IMAGE must be digest-pinned"
    [[ "$PYTHON_IMAGE" != *":latest"* && "$NODE_IMAGE" != *":latest"* ]] \
        || die "base images must not use :latest"
    if [[ ! "$UV_VERSION" =~ ^[0-9]+\.[0-9]+ ]]; then
        die "UV_VERSION must be a concrete version"
    fi
    if [[ -n "${CDN_BASE_URL:-}" && "$CDN_BASE_URL" != https://* ]]; then
        die "CDN_BASE_URL must use https:// when set"
    fi
    if [[ -n "${SENTRY_DSN:-}" && "$SENTRY_DSN" != https://* ]]; then
        die "SENTRY_DSN must use https:// when set"
    fi

    validate_browser_publish_contract
    validate_backup_contract
}

validate_rollback_env() {
    # Emergency application rollback does not need TLS files, SMTP, legal
    # labels or a release Git ref. It does need the env values Compose uses to
    # render the app services safely.
    require_env \
        DJANGO_SETTINGS_MODULE DJANGO_SECRET_KEY DJANGO_ALLOWED_HOSTS \
        POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD DATABASE_URL \
        REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL \
        REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL UV_VERSION \
        PROD_DOMAIN PROD_BIND_IP PROD_HTTP_PORT PROD_HTTPS_PORT TLS_CERT_DIR PROXY_SUBNET

    local name
    for name in DJANGO_SETTINGS_MODULE DJANGO_SECRET_KEY DJANGO_ALLOWED_HOSTS \
        POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD DATABASE_URL \
        REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL \
        REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL UV_VERSION \
        PROD_DOMAIN PROD_BIND_IP PROD_HTTP_PORT PROD_HTTPS_PORT TLS_CERT_DIR PROXY_SUBNET; do
        reject_placeholder "$name"
    done

    [[ "$DJANGO_SETTINGS_MODULE" == "config.settings.prod" ]] \
        || die "DJANGO_SETTINGS_MODULE must be config.settings.prod"
    [[ -n "$DJANGO_SECRET_KEY" ]] || die "DJANGO_SECRET_KEY must not be empty"
    validate_domain PROD_DOMAIN
    [[ "$TLS_CERT_DIR" == /* ]] || die "TLS_CERT_DIR must be an absolute host path"
    [[ "$PROD_HTTP_PORT" =~ ^[0-9]+$ && "$PROD_HTTPS_PORT" =~ ^[0-9]+$ ]] \
        || die "PROD_HTTP_PORT and PROD_HTTPS_PORT must be numeric"
    (( PROD_HTTP_PORT >= 1 && PROD_HTTP_PORT <= 65535 )) || die "invalid PROD_HTTP_PORT"
    (( PROD_HTTPS_PORT >= 1 && PROD_HTTPS_PORT <= 65535 )) || die "invalid PROD_HTTPS_PORT"
    "$PYTHON_BIN" - "$PROD_BIND_IP" <<'PY' || die "PROD_BIND_IP must be an IPv4 address"
import ipaddress
import sys
ipaddress.IPv4Address(sys.argv[1])
PY
    "$PYTHON_BIN" - "$PROXY_SUBNET" <<'PY' || die "PROXY_SUBNET must be a private IPv4 CIDR"
import ipaddress
import sys
network = ipaddress.ip_network(sys.argv[1], strict=True)
if network.version != 4 or not network.is_private:
    raise SystemExit(1)
PY
    [[ "$DATABASE_URL" =~ ^postgres(ql)?:// ]] || die "DATABASE_URL must use postgres://"
    local url_var
    for url_var in REDIS_CACHE_URL REDIS_BROKER_URL CELERY_BROKER_URL REDIS_THROTTLE_URL CELERY_ZIP_BROKER_URL; do
        [[ "${!url_var}" =~ ^redis:// ]] || die "$url_var must use redis://"
    done
    if [[ ! "$UV_VERSION" =~ ^[0-9]+\.[0-9]+ ]]; then
        die "UV_VERSION must be a concrete version"
    fi
    validate_browser_publish_contract
    validate_backup_contract
}

validate_git() {
    require_cmd "$GIT_BIN"
    [[ -n "${RELEASE_GIT_REF:-}" ]] || die "RELEASE_GIT_REF is required"
    local sha ref branch status
    sha="$("$GIT_BIN" rev-parse HEAD 2>/dev/null)" || die "cannot resolve Git HEAD"
    [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || die "Git HEAD is not a full 40-character SHA"
    status="$("$GIT_BIN" status --porcelain)" || die "cannot inspect Git worktree"
    [[ -z "$status" ]] || die "Git worktree must be clean before a production release"
    ref="$("$GIT_BIN" rev-parse --verify "${RELEASE_GIT_REF}^{commit}" 2>/dev/null)" \
        || die "RELEASE_GIT_REF does not resolve: $RELEASE_GIT_REF"
    [[ "$sha" == "$ref" ]] || die "HEAD does not match RELEASE_GIT_REF"
    branch="$("$GIT_BIN" symbolic-ref --short -q HEAD || true)"
    case "$branch" in
        main|release/*) ;;
        "")
            # A commit expression can resolve to HEAD without naming a release.
            local tag_ref tag_sha
            tag_ref="refs/tags/${RELEASE_GIT_REF#refs/tags/}"
            "$GIT_BIN" check-ref-format "$tag_ref" || die "invalid release tag"
            tag_sha="$("$GIT_BIN" rev-parse --verify "${tag_ref}^{commit}" 2>/dev/null)" \
                || die "detached HEAD requires a release tag"
            [[ "$sha" == "$tag_sha" ]] || die "release tag does not match detached HEAD"
            ;;
        *) die "refusing production release from branch $branch (use main, release/*, or a detached release tag)" ;;
    esac
    RELEASE_SHA="$sha"
    export IMAGE_TAG="sha-$sha"
}

validate_certs() {
    require_cmd "$OPENSSL_BIN"
    local cert_var key_var domain host_path subject issuer
    local -a cert_vars=(SSL_CERT GAMES_SSL_CERT)
    local -a key_vars=(SSL_KEY GAMES_SSL_KEY)
    local -a hosts=("$PROD_DOMAIN" "smoke.${GAMES_DOMAIN}")
    local i
    for i in "${!cert_vars[@]}"; do
        cert_var="${cert_vars[$i]}"
        key_var="${key_vars[$i]}"
        domain="${hosts[$i]}"
        host_path="$TLS_CERT_DIR/${!cert_var#/etc/nginx/certs/}"
        [[ -f "$host_path" && -r "$host_path" ]] \
            || die "$cert_var is missing or unreadable at $host_path"
        local key_path="$TLS_CERT_DIR/${!key_var#/etc/nginx/certs/}"
        [[ -f "$key_path" && -r "$key_path" ]] \
            || die "$key_var is missing or unreadable at $key_path"
        "$OPENSSL_BIN" x509 -in "$host_path" -noout -checkend 0 >/dev/null 2>&1 \
            || die "$cert_var is expired or unreadable"
        "$OPENSSL_BIN" x509 -in "$host_path" -noout -checkhost "$domain" >/dev/null 2>&1 \
            || die "$cert_var does not cover $domain"
        subject="$("$OPENSSL_BIN" x509 -in "$host_path" -noout -subject -nameopt RFC2253)"
        issuer="$("$OPENSSL_BIN" x509 -in "$host_path" -noout -issuer -nameopt RFC2253)"
        [[ "${subject#subject=}" != "${issuer#issuer=}" ]] \
            || die "$cert_var is self-signed; production requires a CA-issued certificate"
        local cert_pub key_pub
        cert_pub="$("$OPENSSL_BIN" x509 -in "$host_path" -noout -pubkey)" \
            || die "cannot read the public key from $cert_var"
        key_pub="$("$OPENSSL_BIN" pkey -in "$key_path" -pubout 2>/dev/null)" \
            || die "$key_var is not a readable private key"
        [[ "$cert_pub" == "$key_pub" ]] \
            || die "$key_var does not match $cert_var"
    done
}

render_nginx() {
    require_cmd "$PYTHON_BIN"
    mkdir -p "$(dirname "$RENDER_PATH")"
    "$PYTHON_BIN" "$REPO_ROOT/infra/scripts/render_prod_nginx.py" \
        --template "$REPO_ROOT/infra/nginx/prod.conf.j2" \
        --output "$RENDER_PATH"
}

check_nginx() {
    "$DOCKER_BIN" run --rm --add-host web-proxy:127.0.0.1 \
        --group-add 10002 \
        -v "$RENDER_PATH:/etc/nginx/nginx.conf:ro" \
        -v "$TLS_CERT_DIR:/etc/nginx/certs:ro" \
        --entrypoint nginx "$NGINX_IMAGE" -t
}

start_infra() {
    compose up -d --wait --wait-timeout 180 db redis-cache redis-broker redis-zip redis-throttle
}

build_image() {
    compose build
}

migrate_once() {
    compose run --rm --no-deps web python manage.py migrate --noinput
}

collect_static() {
    compose run --rm --no-deps web python manage.py collectstatic --noinput
}

collect_static_previous() {
    compose run --rm --no-deps web python manage.py collectstatic --noinput
}

check_deploy() {
    compose run --rm --no-deps web python manage.py check --deploy
}

start_services() {
    compose --profile beat up -d --wait --wait-timeout 300 --scale beat=1
}

acquire_state_lock() {
    mkdir -p "$STATE_DIR" || die "cannot create release state directory $STATE_DIR"
    chmod 700 "$STATE_DIR" || die "cannot protect release state directory $STATE_DIR"
    exec 9>"$LOCK_FILE" || die "cannot open release lock $LOCK_FILE"
    flock -n 9 || die "another release/rollback operation is running"
}

validate_state() {
    [[ -f "$STATE_FILE" ]] || return 0
    local mode
    mode="$(stat -c '%a' "$STATE_FILE" 2>/dev/null || true)"
    if [[ -n "$mode" ]] && (( (8#$mode & 077) != 0 )); then
        die "release state must not be group/world readable (chmod 600): $STATE_FILE"
    fi
    local line
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ -z "$line" ]] && continue
        [[ "$line" =~ ^sha-[0-9a-f]{40}\|[0-9a-f]{40}\|[0-9T:Z-]+$ ]] \
            || die "release state file is corrupt: $STATE_FILE"
    done < "$STATE_FILE"
}

read_history() {
    HISTORY=()
    [[ -f "$STATE_FILE" ]] || return 0
    mapfile -t HISTORY < "$STATE_FILE" || die "cannot read release state $STATE_FILE"
}

current_release() {
    read_history
    (( ${#HISTORY[@]} > 0 )) || die "no successful production release is registered"
    printf '%s\n' "${HISTORY[0]}"
}

previous_release() {
    read_history
    (( ${#HISTORY[@]} > 1 )) || die "no previous successful production release is registered"
    printf '%s\n' "${HISTORY[1]}"
}

release_tag() {
    printf '%s\n' "${1%%|*}"
}

release_sha() {
    local rest="${1#*|}"
    printf '%s\n' "${rest%%|*}"
}

release_timestamp() {
    printf '%s\n' "${1##*|}"
}

last_successful_release() {
    read_history
    if (( ${#HISTORY[@]} == 0 )); then
        printf 'none\n'
        return 0
    fi
    release_tag "${HISTORY[0]}"
}

validate_pending() {
    PENDING_LINE=""
    PENDING_TAG=""
    PENDING_SHA=""
    PENDING_LAST_GOOD=""
    PENDING_PHASE=""
    PENDING_STARTED=""
    [[ -f "$PENDING_FILE" ]] || return 0

    local mode
    mode="$(stat -c '%a' "$PENDING_FILE" 2>/dev/null || true)"
    if [[ -n "$mode" ]] && (( (8#$mode & 077) != 0 )); then
        die "pending release state must not be group/world readable (chmod 600): $PENDING_FILE"
    fi

    local -a pending_lines=()
    mapfile -t pending_lines < "$PENDING_FILE" || die "cannot read pending release state $PENDING_FILE"
    (( ${#pending_lines[@]} == 1 )) || die "pending release state is corrupt: $PENDING_FILE"
    local line="${pending_lines[0]}"
    [[ "$line" =~ ^sha-[0-9a-f]{40}\|[0-9a-f]{40}\|(sha-[0-9a-f]{40}|none)\|(pre_migrate|migrating|post_migrate|switching|post_services|committed)\|[0-9T:Z-]+$ ]] \
        || die "pending release state is corrupt: $PENDING_FILE"
    IFS='|' read -r PENDING_TAG PENDING_SHA PENDING_LAST_GOOD PENDING_PHASE PENDING_STARTED <<< "$line"
    [[ "$PENDING_TAG" == "sha-$PENDING_SHA" ]] \
        || die "pending release tag and SHA do not match: $PENDING_FILE"

    if [[ "$PENDING_LAST_GOOD" != "none" ]]; then
        read_history
        local found=0 item
        for item in "${HISTORY[@]}"; do
            if [[ "$(release_tag "$item")" == "$PENDING_LAST_GOOD" ]]; then
                found=1
                break
            fi
        done
        (( found )) \
            || die "pending release last-known-good $PENDING_LAST_GOOD is not in successful history"
    fi
}

clear_pending() {
    [[ -f "$PENDING_FILE" ]] || return 0
    rm -f "$PENDING_FILE" || die "cannot clear pending release state $PENDING_FILE"
    printf 'pending release state cleared: %s\n' "$PENDING_FILE"
}

write_pending() {
    local tag="$1" sha="$2" last_good="$3" phase="$4" started="$5" tmp
    tmp="$(mktemp "$STATE_DIR/.pending.XXXXXX")" || die "cannot create temporary pending state"
    chmod 600 "$tmp" || die "cannot protect temporary pending state"
    printf '%s|%s|%s|%s|%s\n' "$tag" "$sha" "$last_good" "$phase" "$started" > "$tmp" \
        || die "cannot write pending release state"
    mv -f "$tmp" "$PENDING_FILE" || die "cannot commit pending release state"
    chmod 600 "$PENDING_FILE" || true
}

pending_is_committed() {
    [[ -n "$PENDING_TAG" ]] || return 1
    case "$PENDING_PHASE" in
        post_services|committed) ;;
        *) return 1 ;;
    esac
    read_history
    (( ${#HISTORY[@]} > 0 )) || return 1
    local top="${HISTORY[0]}" top_tag top_sha top_timestamp
    top_tag="$(release_tag "$top")"
    top_sha="$(release_sha "$top")"
    top_timestamp="$(release_timestamp "$top")"
    [[ "$top_tag" == "$PENDING_TAG" && "$top_sha" == "$PENDING_SHA" ]] || return 1
    [[ "$top_timestamp" == "$PENDING_STARTED" || "$top_timestamp" > "$PENDING_STARTED" ]]
}

reconcile_pending() {
    # Returns 0 when there is no pending release or a committed one was
    # cleared; returns 1 for an unresolved failed release.
    [[ -f "$PENDING_FILE" ]] || return 0
    validate_pending
    if pending_is_committed; then
        printf 'pending release %s was already committed; clearing stale marker\n' "$PENDING_TAG" >&2
        clear_pending
        return 0
    fi
    return 1
}

assert_no_unresolved_pending() {
    if ! reconcile_pending; then
        die "unresolved pending release $PENDING_TAG (phase $PENDING_PHASE, last known good $PENDING_LAST_GOOD); run rollback.sh --confirm or resolve manually"
    fi
}

assert_no_active_profile_jobs() {
    # Do not stop or interrupt a running backup/restore-check job. The
    # operator must wait for completion or stop it explicitly, then rerun.
    # Profiles are selected explicitly for read-only `ps`; this does not start
    # either service and keeps detection independent of the operator's
    # ordinary rollback command, where profiles are not enabled.
    local running service
    running="$(compose --profile backup --profile restore-check \
        ps --all --status running --status restarting --status paused --services)" \
        || die "cannot determine active backup/restore-check services"
    for service in backup restore-check; do
        if grep -qx "$service" <<< "$running"; then
            die "active $service service detected; wait for it to finish or stop it explicitly, then rerun rollback"
        fi
    done
}

prepare_backup_secret() {
    # Docker Compose file secrets are 0444 inside the container, but PR #4
    # deliberately rejects passphrase files wider than 0600. The root-only
    # init service copies the secret into a named volume as 0600 owned by the
    # app UID. It lives in its own profile so the ordinary --profile beat
    # startup cannot run the one-shot again (a completed one-shot makes
    # `up --wait` exit nonzero); wrappers enable it explicitly here.
    compose --profile backup-secret-init run --rm --no-deps backup-secret-init \
        || die "failed to materialize the backup passphrase secret"
}

record_release() {
    local tag="$1" sha="$2" timestamp tmp
    timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    tmp="$(mktemp "$STATE_DIR/.releases.XXXXXX")" || die "cannot create temporary state file"
    chmod 600 "$tmp" || die "cannot protect temporary state file"
    printf '%s|%s|%s\n' "$tag" "$sha" "$timestamp" > "$tmp"
    if [[ -f "$STATE_FILE" ]]; then
        cat "$STATE_FILE" >> "$tmp" || die "cannot copy release history"
    fi
    mv -f "$tmp" "$STATE_FILE" || die "cannot commit release state"
    chmod 600 "$STATE_FILE" || true
}

drop_current_release() {
    local tmp
    [[ -f "$STATE_FILE" ]] || die "release state is missing"
    tmp="$(mktemp "$STATE_DIR/.releases.XXXXXX")" || die "cannot create temporary state file"
    chmod 600 "$tmp" || die "cannot protect temporary state file"
    tail -n +2 "$STATE_FILE" > "$tmp" || die "cannot rewrite release history"
    mv -f "$tmp" "$STATE_FILE" || die "cannot commit release state"
    chmod 600 "$STATE_FILE" || true
}

smoke_connect_ip() {
    local ip="${SMOKE_CONNECT_IP:-$PROD_BIND_IP}"
    if [[ "$ip" == "0.0.0.0" || "$ip" == "::" ]]; then
        ip="127.0.0.1"
    fi
    printf '%s\n' "$ip"
}

http_code() {
    local url="$1"
    shift
    local code
    code="$("$CURL_BIN" --silent --show-error --max-time 10 \
        --output /dev/null --write-out '%{http_code}' "$@" "$url" 2>/dev/null || true)"
    [[ "$code" =~ ^[0-9]{3}$ ]] || code="000"
    printf '%s\n' "$code"
}

smoke_check_200() {
    local label="$1" url="$2"
    shift 2
    local code
    code="$(http_code "$url" "$@")"
    [[ "$code" == "200" ]] || die "smoke $label failed: HTTP $code ($url)"
    printf 'smoke: %s HTTP 200\n' "$label"
}

smoke_health() {
    local ip
    ip="$(smoke_connect_ip)"
    local base="https://${PROD_DOMAIN}:${PROD_HTTPS_PORT}"
    local resolve=(--resolve "${PROD_DOMAIN}:${PROD_HTTPS_PORT}:${ip}")
    smoke_check_200 healthz "$base/healthz" "${resolve[@]}"
    smoke_check_200 readyz "$base/readyz" "${resolve[@]}"
}

smoke_rollback_health() {
    # readyz intentionally includes the backup-readiness gate (PR #4 scope).
    # An application rollback must not be blocked by backup staleness, so the
    # rollback health gate checks Django liveness and a DB-backed home page.
    local ip
    ip="$(smoke_connect_ip)"
    local base="https://${PROD_DOMAIN}:${PROD_HTTPS_PORT}"
    local resolve=(--resolve "${PROD_DOMAIN}:${PROD_HTTPS_PORT}:${ip}")
    smoke_check_200 healthz "$base/healthz" "${resolve[@]}"
    smoke_check_200 home "$base/en/" "${resolve[@]}"
}

smoke_common() {
    local ip
    ip="$(smoke_connect_ip)"
    local base_https="https://${PROD_DOMAIN}:${PROD_HTTPS_PORT}"
    local base_http="http://${PROD_DOMAIN}:${PROD_HTTP_PORT}"
    local resolve_https=(--resolve "${PROD_DOMAIN}:${PROD_HTTPS_PORT}:${ip}")
    local resolve_http=(--resolve "${PROD_DOMAIN}:${PROD_HTTP_PORT}:${ip}")
    local static_path="${SMOKE_STATIC_PATH:-/static/dist/app.css}"

    smoke_check_200 home "$base_https/en/" "${resolve_https[@]}"
    smoke_check_200 static "$base_https$static_path" "${resolve_https[@]}"

    local redirect_code
    redirect_code="$(http_code "$base_http/" "${resolve_http[@]}")"
    [[ "$redirect_code" == "308" ]] \
        || die "smoke http-redirect failed: expected HTTP 308, got $redirect_code"
    printf 'smoke: http-redirect HTTP 308\n'

    local unknown_code
    unknown_code="$(http_code "http://unknown.invalid:${PROD_HTTP_PORT}/" \
        --resolve "unknown.invalid:${PROD_HTTP_PORT}:${ip}")"
    case "$unknown_code" in
        000|444) printf 'smoke: unknown-host rejected (%s)\n' "$unknown_code" ;;
        *) die "smoke unknown-host failed: HTTP $unknown_code" ;;
    esac

    local games_code
    games_code="$(http_code "https://smoke.${GAMES_DOMAIN}:${PROD_HTTPS_PORT}/" \
        --resolve "smoke.${GAMES_DOMAIN}:${PROD_HTTPS_PORT}:${ip}")"
    [[ "$games_code" == "404" ]] \
        || die "smoke games-host failed: expected HTTP 404 for the runtime root, got $games_code"
    printf 'smoke: games-host routed HTTP 404\n'
}

smoke_all() {
    smoke_health
    smoke_common
}

smoke_bootstrap() {
    # First deployment: no backup can exist before the application is running.
    # Liveness and routing are checked; /readyz remains fail-closed until the
    # owner runs a real backup/restore drill through profile.sh.
    local ip
    ip="$(smoke_connect_ip)"
    local base="https://${PROD_DOMAIN}:${PROD_HTTPS_PORT}"
    local resolve=(--resolve "${PROD_DOMAIN}:${PROD_HTTPS_PORT}:${ip}")
    smoke_check_200 healthz "$base/healthz" "${resolve[@]}"
    smoke_common
}
