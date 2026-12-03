#!/usr/bin/env bash
# profile.sh — run the backup or restore-check profile on the current
# successful release image.
#
# Usage:
#   ./infra/scripts/profile.sh backup
#   ./infra/scripts/profile.sh restore-check
#
# This is an operational wrapper around the PR #4 profile services. It never
# uses the base compose dev fallback: IMAGE_TAG is taken from the protected
# successful-release history, and both the production env contract and the
# backup contract are validated first.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=production_lib.sh
source "$SCRIPT_DIR/production_lib.sh"

SERVICE="${1:-}"
case "$SERVICE" in
    backup|restore-check) ;;
    *)
        printf 'usage: %s backup|restore-check\n' "$0" >&2
        exit 2
        ;;
esac

trap 'printf "FAIL: profile %s aborted\n" "$SERVICE" >&2' ERR

parse_env_file
validate_release_env
validate_compose_version
acquire_state_lock
validate_state
validate_pending
assert_no_unresolved_pending

tag="$(last_successful_release)"
[[ "$tag" =~ ^sha-[0-9a-f]{40}$ ]] \
    || die "no successful immutable release image is registered"

"$DOCKER_BIN" image inspect "ba/app:$tag" >/dev/null 2>&1 \
    || die "release image ba/app:$tag is not present locally; refusing profile run"

export IMAGE_TAG="$tag"
compose config --quiet
prepare_backup_secret
compose --profile "$SERVICE" run --rm "$SERVICE"
printf 'profile %s completed on %s\n' "$SERVICE" "$tag"
