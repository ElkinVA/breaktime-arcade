"""Retention purge for the game import wizard (§2.22, RETENTION_PROPOSAL §D).

``GameImportDraft`` lives 7 days since its last change. Deleting a draft also
cascades its ``ZipExtractionJob`` rows, so the reported count is taken from
the per-model deletion report rather than the overall total. The strict
``updated_at`` cutoff makes the purge idempotent under at-least-once delivery
(R-036): a rerun deletes nothing.

Candidate retention has no normative term in BA-PLAT-4.2 Appendix D yet.
``CANDIDATE_RETENTION_DAYS`` therefore defaults to 0 (disabled/fail-safe); an
owner decision must set a concrete value before this purge is active.
"""

from __future__ import annotations

import functools
import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.pipeline.models import GameImportDraft, GameVersionCandidate

logger = logging.getLogger(__name__)

GAME_IMPORT_DRAFT_RETENTION_DAYS = 7


def _now(value: datetime | None) -> datetime:
    return value or timezone.now()


def _purge(queryset: QuerySet[Any]) -> int:
    _, per_model = queryset.delete()
    return int(per_model.get(GameImportDraft._meta.label, 0))


def purge_expired_import_drafts(*, now: datetime | None = None) -> int:
    """Remove import drafts unchanged for more than 7 days."""
    cutoff = _now(now) - timedelta(days=GAME_IMPORT_DRAFT_RETENTION_DAYS)
    return _purge(GameImportDraft.objects.filter(updated_at__lt=cutoff))


def _remove_private_tree(path: Path, root: Path) -> bool:
    try:
        root = root.resolve()
        target = path.resolve()
    except OSError:
        return False
    if target == root or root not in target.parents:
        return False
    if target.is_symlink() or not target.is_dir():
        return False
    try:
        shutil.rmtree(target)
    except OSError:
        return False
    return not target.exists()


def _cleanup_asset_file(path: str, root: Path) -> None:
    try:
        resolved_root = Path(root).resolve()
        target = Path(path).resolve()
    except OSError:
        return
    if resolved_root not in target.parents:
        return
    if target.is_symlink() or not target.is_file():
        return
    try:
        target.unlink(missing_ok=True)
    except OSError:
        return


def _candidate_retention_days() -> int:
    try:
        return max(0, int(getattr(settings, "CANDIDATE_RETENTION_DAYS", 0)))
    except TypeError, ValueError:
        return 0


def purge_expired_candidates(*, now: datetime | None = None) -> int:
    """Remove terminal non-published candidates when an owner term is configured.

    Published versions and their runtime/snapshot data are never candidates in
    a terminal cleanup state and are additionally guarded below. The operation
    is idempotent and row-locked, so concurrent cleanup runs are safe.
    """
    days = _candidate_retention_days()
    if days <= 0:
        return 0
    timestamp = _now(now)
    cutoff = timestamp - timedelta(days=days)
    candidates = GameVersionCandidate.objects.filter(
        status__in=[
            GameVersionCandidate.STATUS_CANCELLED,
            GameVersionCandidate.STATUS_EXPIRED,
            GameVersionCandidate.STATUS_FAILED,
        ]
    ).filter(Q(expires_at__lt=timestamp) | Q(expires_at__isnull=True, updated_at__lt=cutoff))
    candidate_ids = list(candidates.values_list("id", flat=True))
    removed = 0
    for candidate_id in candidate_ids:
        with transaction.atomic():
            candidate = (
                GameVersionCandidate.objects.select_for_update().filter(pk=candidate_id).first()
            )
            if candidate is None or candidate.status not in {
                GameVersionCandidate.STATUS_CANCELLED,
                GameVersionCandidate.STATUS_EXPIRED,
                GameVersionCandidate.STATUS_FAILED,
            }:
                continue
            expires = candidate.expires_at
            if expires is not None and expires >= timestamp:
                continue
            if expires is None and candidate.updated_at >= cutoff:
                continue
            version = candidate.version
            if version is not None:
                if version.current_for_games.exists():
                    continue
                from apps.crm.models import AdminAuditLog

                if AdminAuditLog.objects.filter(
                    action__in=[
                        AdminAuditLog.ACTION_GAME_PUBLISHED,
                        AdminAuditLog.ACTION_GAME_ROLLED_BACK,
                    ],
                    after_data__current_version_id=str(version.pk),
                ).exists():
                    continue
            candidate_status = candidate.status
            candidate_id_str = str(candidate.pk)
            game_id = candidate.game_id
            version_id = str(candidate.version_id) if candidate.version_id else None
            private_runtime = candidate.private_runtime_path
            asset_files = []
            if version is not None:
                asset_files = [
                    str(asset.file.path) for asset in version.catalog_assets.all() if asset.file
                ]
            candidate.delete()
            if version is not None:
                version.delete()
            from apps.crm.models import AdminAuditLog
            from apps.crm.services.audit import record_audit

            record_audit(
                actor=None,
                action=AdminAuditLog.ACTION_GAME_CANDIDATE_CLEANED,
                object_type="game",
                object_id=game_id,
                before={
                    "candidate_id": candidate_id_str,
                    "version_id": version_id,
                    "status": candidate_status,
                },
                after={"candidate_id": candidate_id_str, "status": "deleted"},
                ip=None,
            )
            removed += 1
            if private_runtime:
                transaction.on_commit(
                    functools.partial(
                        _remove_private_tree,
                        Path(private_runtime),
                        Path(settings.ZIP_CANDIDATE_RUNTIME_ROOT),
                    )
                )
            for asset_path in asset_files:
                transaction.on_commit(
                    functools.partial(
                        _cleanup_asset_file,
                        asset_path,
                        Path(settings.ZIP_CANDIDATE_ASSET_ROOT),
                    )
                )
    return removed


def cleanup_pipeline_retention(*, now: datetime | None = None) -> dict[str, int]:
    """Run the pipeline purges and return per-type deletion counts."""
    return {
        "game_import_drafts": purge_expired_import_drafts(now=now),
        "game_version_candidates": purge_expired_candidates(now=now),
    }
