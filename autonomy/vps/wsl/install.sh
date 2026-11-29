#!/usr/bin/env bash
# Link the canonical WSL autonomy user units into systemd.
#
# Idempotent: existing correct symlinks are kept, unrelated files are refused.
# Enabling or starting the timer/service is intentionally an explicit owner step.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNITS=(ba-autonomy-orchestrator.service ba-autonomy-orchestrator.timer)

_path_is_unsafe() {
    local path="$1"
    if [[ ! -O "$path" ]]; then
        return 0
    fi
    find "$path" -maxdepth 0 -perm /022 -print -quit | grep -q .
}

command -v systemctl >/dev/null 2>&1 || {
    echo "systemctl is required" >&2
    exit 1
}
mkdir -p "$UNIT_DIR"

for unit in "${UNITS[@]}"; do
    source_path="$REPO_ROOT/autonomy/vps/wsl/$unit"
    target="$UNIT_DIR/$unit"
    if [[ ! -f "$source_path" ]]; then
        echo "missing canonical unit: $source_path" >&2
        exit 1
    fi
    if _path_is_unsafe "$source_path"; then
        echo "unsafe unit ownership/permissions: $source_path" >&2
        exit 1
    fi
    source_dir="$(dirname "$source_path")"
    for path in "$source_dir" "$REPO_ROOT"; do
        if _path_is_unsafe "$path"; then
            echo "unsafe unit directory permissions: $path" >&2
            exit 1
        fi
    done
    if [[ -L "$target" ]]; then
        current="$(readlink -f "$target")"
        if [[ "$current" == "$source_path" ]]; then
            echo "already linked: $unit -> $source_path"
            continue
        fi
        echo "refusing to replace an unrelated symlink: $target -> $current" >&2
        exit 1
    fi
    if [[ -e "$target" ]]; then
        echo "refusing to replace an existing unit file: $target" >&2
        exit 1
    fi
    systemctl --user link "$source_path"
done

systemctl --user daemon-reload
systemctl --user show "${UNITS[0]}" "${UNITS[1]}" \
    -p LoadState -p FragmentPath -p ActiveState -p UnitFileState
echo "Units linked. Enabling/starting the timer remains an explicit owner step."
