#!/usr/bin/env bash
# release.sh — safe production release.
#
# Usage:
#   ./infra/scripts/release.sh            # full release
#   ./infra/scripts/release.sh --check    # preflight only (no build/up/state)
#
# The environment defaults to .env.production and is parsed as data, never
# sourced. A real deployment is an owner action; this script refuses unsafe
# placeholders, dirty Git state, non-production refs and missing infrastructure.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=production_lib.sh
source "$SCRIPT_DIR/production_lib.sh"

MODE="release"
case "${1:-}" in
    "")
        ;;
    --check)
        MODE="check"
        ;;
    *)
        printf 'usage: %s [--check]\n' "$0" >&2
        exit 2
        ;;
esac

trap 'printf "FAIL: release aborted; release state was not changed\n" >&2' ERR

parse_env_file
validate_release_env
validate_git
validate_compose_version
acquire_state_lock
validate_state
validate_certs
render_nginx
check_nginx
compose config --quiet

if [[ "$MODE" == "check" ]]; then
    printf 'preflight OK: env, git, certs, nginx and compose config are valid\n'
    exit 0
fi

build_image
start_infra
check_deploy
migrate_once
collect_static
start_services
smoke_all
record_release "$IMAGE_TAG" "$RELEASE_SHA"

printf 'release OK: %s (%s)\n' "$IMAGE_TAG" "$RELEASE_SHA"
printf 'release state: %s\n' "$STATE_FILE"
