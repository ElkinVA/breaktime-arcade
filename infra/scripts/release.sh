#!/usr/bin/env bash
# release.sh — safe production release.
#
# Usage:
#   ./infra/scripts/release.sh            # full release (readyz gate required)
#   ./infra/scripts/release.sh --check    # preflight only (no build/up/app switch;
#                                         # may clear a stale committed pending marker)
#   ./infra/scripts/release.sh --bootstrap # first deployment only: writes the
#                                         # initial successful history while the
#                                         # backup gate is still not ready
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
    --bootstrap)
        MODE="bootstrap"
        ;;
    *)
        printf 'usage: %s [--check|--bootstrap]\n' "$0" >&2
        exit 2
        ;;
esac

trap 'printf "FAIL: release aborted; no automatic rollback was performed; inspect successful history %s and pending state %s\n" "$STATE_FILE" "$PENDING_FILE" >&2' ERR

parse_env_file
validate_release_env
validate_git
validate_compose_version
acquire_state_lock
validate_state
validate_pending
assert_no_unresolved_pending
last_known_good="$(last_successful_release)"
if [[ "$MODE" == "bootstrap" && "$last_known_good" != "none" ]]; then
    die "bootstrap is allowed only when no successful release exists"
fi
validate_certs
render_nginx
check_nginx
compose config --quiet

if [[ "$MODE" == "check" ]]; then
    printf 'preflight OK: env, git, certs, nginx and compose config are valid\n'
    exit 0
fi

pending_started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
build_image
prepare_backup_secret
start_infra
check_deploy

write_pending "$IMAGE_TAG" "$RELEASE_SHA" "$last_known_good" "pre_migrate" "$pending_started"
write_pending "$IMAGE_TAG" "$RELEASE_SHA" "$last_known_good" "migrating" "$pending_started"
migrate_once
write_pending "$IMAGE_TAG" "$RELEASE_SHA" "$last_known_good" "post_migrate" "$pending_started"
collect_static
write_pending "$IMAGE_TAG" "$RELEASE_SHA" "$last_known_good" "switching" "$pending_started"
start_services
write_pending "$IMAGE_TAG" "$RELEASE_SHA" "$last_known_good" "post_services" "$pending_started"
if [[ "$MODE" == "bootstrap" ]]; then
    smoke_bootstrap
else
    smoke_all
fi
record_release "$IMAGE_TAG" "$RELEASE_SHA"
write_pending "$IMAGE_TAG" "$RELEASE_SHA" "$last_known_good" "committed" "$pending_started"
clear_pending

printf 'release OK: %s (%s)\n' "$IMAGE_TAG" "$RELEASE_SHA"
printf 'release state: %s\n' "$STATE_FILE"
printf 'last known good before this release: %s\n' "$last_known_good"
