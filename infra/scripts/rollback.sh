#!/usr/bin/env bash
# rollback.sh — switch the application back to the previous successful image.
#
# Usage:
#   ./infra/scripts/rollback.sh --confirm
#
# This is application rollback only. It never removes volumes, never touches
# PostgreSQL/schema/data and never calls restore.sh, pg_restore or migrate
# --fake. If the previous image is missing or release state is invalid it
# refuses before changing anything.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=production_lib.sh
source "$SCRIPT_DIR/production_lib.sh"

if [[ "${1:-}" != "--confirm" ]]; then
    printf 'usage: %s --confirm\n' "$0" >&2
    printf 'rollback is destructive to the running application version and requires explicit confirmation\n' >&2
    exit 2
fi

trap 'printf "FAIL: rollback aborted; release state was not changed\n" >&2' ERR

parse_env_file
validate_rollback_env
validate_compose_version
acquire_state_lock
validate_state

previous_line="$(previous_release)"
previous_tag="$(release_tag "$previous_line")"
[[ "$previous_tag" =~ ^sha-[0-9a-f]{40}$ ]] \
    || die "release state does not contain a valid previous sha-* tag"

"$DOCKER_BIN" image inspect "ba/app:$previous_tag" >/dev/null 2>&1 \
    || die "previous image ba/app:$previous_tag is not present locally; refusing rollback"

export IMAGE_TAG="$previous_tag"
compose config --quiet

# Rebuild the static manifest with the previous image so hashed asset names
# match the old templates. This changes only app static files, never data.
collect_static_previous

compose --profile beat up -d --no-deps --force-recreate --wait --wait-timeout 300 \
    --scale beat=1 web worker zip-worker browser-autotest beat

smoke_rollback_health
drop_current_release

printf 'rollback OK: application is now %s (previous release)\n' "$previous_tag"
printf 'release state: %s\n' "$STATE_FILE"
printf 'data, schema and backups were not changed; see docs/runbook/rollback.md\n'
