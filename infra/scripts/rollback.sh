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

trap 'printf "FAIL: rollback aborted; inspect successful history %s and pending state %s\n" "$STATE_FILE" "$PENDING_FILE" >&2' ERR

parse_env_file
validate_rollback_env
validate_compose_version
acquire_state_lock
validate_state
validate_pending

# Resolve the immutable target without mutating history/pending. This makes
# IMAGE_TAG available to the read-only Compose ps check below; `${IMAGE_TAG:?}`
# in compose.prod.yml otherwise depends on Compose version-specific lazy model
# loading and can make the guard fail before it can inspect jobs.
pending_recovery=0
if [[ -f "$PENDING_FILE" ]]; then
    if pending_is_committed; then
        target_tag="$(release_tag "$(previous_release)")"
    else
        pending_recovery=1
        target_tag="$PENDING_LAST_GOOD"
        [[ "$target_tag" != "none" ]] \
            || die "pending release has no last-known-good image; no automatic application return is possible; inspect $PENDING_FILE"
    fi
else
    target_tag="$(release_tag "$(previous_release)")"
fi
[[ "$target_tag" =~ ^sha-[0-9a-f]{40}$ ]] \
    || die "release state does not contain a valid target sha-* tag"
export IMAGE_TAG="$target_tag"

assert_no_active_profile_jobs

if reconcile_pending; then
    # A committed stale marker is cleared only after the job guard; the target
    # already resolved to the previous successful release above.
    :
else
    pending_recovery=1
    target_tag="$PENDING_LAST_GOOD"
fi

"$DOCKER_BIN" image inspect "ba/app:$target_tag" >/dev/null 2>&1 \
    || die "target image ba/app:$target_tag is not present locally; refusing rollback"

export IMAGE_TAG="$target_tag"
compose config --quiet
prepare_backup_secret

# Rebuild the static manifest with the previous image so hashed asset names
# match the old templates. This changes only app static files, never data.
collect_static_previous

compose --profile beat up -d --no-deps --force-recreate --wait --wait-timeout 300 \
    --scale beat=1 web worker zip-worker autotest-gateway browser-autotest beat

smoke_rollback_health
if (( pending_recovery )); then
    clear_pending
    printf 'rollback OK: application is now %s (pending release last-known-good)\n' "$target_tag"
    printf 'successful release history was not changed; pending state cleared\n'
else
    drop_current_release
    printf 'rollback OK: application is now %s (previous release)\n' "$target_tag"
fi
printf 'release state: %s\n' "$STATE_FILE"
printf 'data, schema and backups were not changed; see docs/runbook/rollback.md\n'
