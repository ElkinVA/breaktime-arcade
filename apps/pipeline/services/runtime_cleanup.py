"""Remove public runtime bundles that are not published versions (§5.5).

A ``GameVersion`` row alone does not prove that its runtime is public: candidate
versions share the table and may have had a pre-commit promotion attempted.
Only current pointers and versions that appear in publication/rollback audit
history are protected.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
from pathlib import Path

from django.conf import settings

from apps.catalog.models import GameVersion

logger = logging.getLogger("apps.pipeline.runtime_cleanup")

RUNTIME_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def _published_version_ids() -> set[str]:
    from apps.crm.models import AdminAuditLog
    from apps.pipeline.models import GameVersionCandidate

    current = {
        str(value)
        for value in GameVersion.objects.filter(current_for_games__isnull=False).values_list(
            "id", flat=True
        )
    }
    published_candidates = {
        str(value)
        for value in GameVersionCandidate.objects.filter(
            status=GameVersionCandidate.STATUS_PUBLISHED,
            version_id__isnull=False,
        ).values_list("version_id", flat=True)
    }
    audited = {
        str(value)
        for value in AdminAuditLog.objects.filter(
            action__in=[
                AdminAuditLog.ACTION_GAME_PUBLISHED,
                AdminAuditLog.ACTION_GAME_ROLLED_BACK,
            ],
            after_data__current_version_id__isnull=False,
        ).values_list("after_data__current_version_id", flat=True)
    }
    return current | published_candidates | audited


def _remove_bundle(entry: os.DirEntry[str]) -> bool:
    if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
        return False
    try:
        shutil.rmtree(entry.path)
    except OSError:
        return False
    return not Path(entry.path).exists()


def cleanup_orphan_runtimes(
    *,
    runtime_root: Path | None = None,
    ttl_seconds: int | None = None,
    now: float | None = None,
) -> dict[str, int]:
    """Delete unreferenced public bundles older than the TTL; idempotent."""
    root = Path(runtime_root or settings.ZIP_PUBLIC_RUNTIME_ROOT)
    if root.is_symlink() or not root.is_dir():
        return {"removed": 0, "skipped": 0}
    ttl = settings.ZIP_RUNTIME_ORPHAN_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    cutoff = (time.time() if now is None else now) - ttl
    published_ids = _published_version_ids()
    referenced = set(
        GameVersion.objects.filter(id__in=published_ids).values_list("runtime_hash", flat=True)
    )
    removed = 0
    skipped = 0
    try:
        hosts = list(os.scandir(root))
    except OSError:
        return {"removed": 0, "skipped": 0}
    for host in hosts:
        if host.is_symlink() or not host.is_dir(follow_symlinks=False):
            continue
        if RUNTIME_HASH_RE.fullmatch(host.name):
            bundles = [(host, host.name)]
        else:
            try:
                bundles = [
                    (entry, entry.name)
                    for entry in os.scandir(host.path)
                    if entry.is_dir(follow_symlinks=False) and RUNTIME_HASH_RE.fullmatch(entry.name)
                ]
            except OSError:
                continue
        for entry, runtime_hash in bundles:
            if runtime_hash in referenced:
                skipped += 1
                continue
            try:
                if entry.is_symlink() or entry.stat(follow_symlinks=False).st_mtime >= cutoff:
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue
            if _remove_bundle(entry):
                removed += 1
                logger.info(
                    "pipeline.runtime_orphan_removed",
                    extra={"runtime_hash": runtime_hash, "path": entry.path},
                )
            else:
                skipped += 1
    return {"removed": removed, "skipped": skipped}
