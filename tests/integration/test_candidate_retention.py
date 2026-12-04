"""Candidate/artifact retention fail-safe behavior."""

from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

import pytest
from django.db.models import ProtectedError
from django.test import override_settings
from django.utils import timezone

from apps.catalog.models import Game, GameVersion, Genre
from apps.crm.models import AdminAuditLog
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services import retention
from apps.pipeline.services.retention import purge_expired_candidates
from apps.pipeline.services.snapshot import (
    SnapshotError,
    cancel_candidate,
    decide_conflict,
)


def _candidate(
    tmp_path: Path,
    status: str,
    *,
    terminal_at=None,
    expires_at=None,
    updated_at=None,
) -> GameVersionCandidate:
    suffix = uuid4().hex[:8]
    genre = Genre.objects.create(code=f"retention-{status}-{suffix}")
    game = Game.objects.create(
        technical_id=f"retention_{status}_{suffix}",
        host_label=f"retention-{status}-{suffix}",
        slug=f"retention-{status}-{suffix}",
        primary_genre=genre,
    )
    version = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="1" * 64,
        runtime_hash="2" * 64,
        sdk_version="1.1.0",
        size_bytes=100,
        manifest={},
        supported_languages=["en"],
    )
    runtime = tmp_path / "candidate-runtime" / "retention" / suffix
    runtime.mkdir(parents=True)
    (runtime / "index.html").write_text("candidate", encoding="utf-8")
    candidate = GameVersionCandidate.objects.create(
        game=game,
        version=version,
        status=status,
        package_hash="3" * 64,
        runtime_hash=version.runtime_hash,
        private_runtime_path=str(runtime),
    )
    updates = {}
    if terminal_at is not None:
        updates["terminal_at"] = terminal_at
    if expires_at is not None:
        updates["expires_at"] = expires_at
    if updated_at is not None:
        updates["updated_at"] = updated_at
    if updates:
        GameVersionCandidate.objects.filter(pk=candidate.pk).update(**updates)
        candidate.refresh_from_db()
    return candidate


def test_missing_configuration_uses_owner_policy() -> None:
    with mock.patch.object(retention, "settings", SimpleNamespace()):
        assert retention._candidate_retention_days() == 7


@pytest.mark.parametrize("configured", [0, -1, 1, 6, 8, 30, None, "invalid", "7"])
@pytest.mark.django_db
def test_configuration_cannot_change_owner_policy(
    tmp_path: Path,
    configured: object,
) -> None:
    """Zero, invalid, shorter, and longer settings must not alter the term."""
    now = timezone.now()
    expired = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    recent = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_EXPIRED,
        terminal_at=now - timedelta(days=6, hours=23),
    )
    with override_settings(CANDIDATE_RETENTION_DAYS=configured):
        assert purge_expired_candidates(now=now) == 1
    assert not GameVersionCandidate.objects.filter(pk=expired.pk).exists()
    assert GameVersionCandidate.objects.filter(pk=recent.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_past_expires_at_does_not_shorten_terminal_retention(tmp_path: Path) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now,
        expires_at=now - timedelta(days=30),
    )
    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_six_days_23_hours_after_terminal_is_retained(tmp_path: Path) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_EXPIRED,
        terminal_at=now - timedelta(days=6, hours=23),
    )
    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_seven_full_days_after_terminal_is_deleted(tmp_path: Path) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_FAILED,
        terminal_at=now - timedelta(days=7, seconds=1),
    )
    assert purge_expired_candidates(now=now) == 1
    assert not GameVersionCandidate.objects.filter(pk=candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_old_updated_at_does_not_override_recent_terminal_transition(
    tmp_path: Path,
) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now,
        updated_at=now - timedelta(days=30),
    )
    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_legacy_terminal_without_terminal_at_is_not_deleted(tmp_path: Path) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        expires_at=now - timedelta(days=30),
        updated_at=now - timedelta(days=30),
    )
    GameVersionCandidate.objects.filter(pk=candidate.pk).update(terminal_at=None)
    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_blocked_and_open_candidates_are_not_cleaned(tmp_path: Path) -> None:
    now = timezone.now()
    old = now - timedelta(days=30)
    blocked = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_BLOCKED,
        expires_at=old,
        updated_at=old,
    )
    open_candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_READY,
        expires_at=old,
        updated_at=old,
    )
    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=blocked.pk).exists()
    assert GameVersionCandidate.objects.filter(pk=open_candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_terminal_candidate_cleanup_is_idempotent_and_audited(
    tmp_path: Path, settings: object, django_capture_on_commit_callbacks: object
) -> None:
    settings.ZIP_CANDIDATE_RUNTIME_ROOT = str(tmp_path / "candidate-runtime")
    settings.ZIP_CANDIDATE_ASSET_ROOT = str(tmp_path / "candidate-assets")
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    game_id = candidate.game_id
    version_id = candidate.version_id
    runtime = Path(candidate.private_runtime_path)
    with django_capture_on_commit_callbacks(execute=True):
        assert purge_expired_candidates(now=now) == 1
        assert purge_expired_candidates(now=now) == 0
    assert not GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert not GameVersion.objects.filter(pk=version_id).exists()
    assert not runtime.exists()
    assert AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_CANDIDATE_CLEANED,
        object_id=game_id,
    ).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_protected_version_does_not_wedge_later_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = timezone.now()
    protected = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    deletable = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    original_delete = GameVersion.delete

    def guarded_delete(self, *args, **kwargs):
        if self.pk == protected.version_id:
            raise ProtectedError("protected legacy reference", {self})
        return original_delete(self, *args, **kwargs)

    monkeypatch.setattr(GameVersion, "delete", guarded_delete)

    assert purge_expired_candidates(now=now) == 1
    assert GameVersionCandidate.objects.filter(pk=protected.pk).exists()
    assert not GameVersionCandidate.objects.filter(pk=deletable.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_published_candidate_and_version_are_never_cleaned(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_PUBLISHED)
    assert purge_expired_candidates() == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()
    shutil.rmtree(Path(candidate.private_runtime_path), ignore_errors=True)


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_current_version_is_never_cleaned_as_terminal_candidate(tmp_path: Path) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    game = candidate.game
    game.current_version = candidate.version
    game.save(update_fields=["current_version"])

    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_audited_publication_version_is_never_cleaned_as_terminal_candidate(
    tmp_path: Path,
) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    AdminAuditLog.objects.create(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_type="game",
        object_id=candidate.game_id,
        after_data={"current_version_id": str(candidate.version_id)},
    )

    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=7)
@pytest.mark.django_db
def test_audited_rollback_version_is_never_cleaned_as_terminal_candidate(
    tmp_path: Path,
) -> None:
    now = timezone.now()
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=now - timedelta(days=10),
    )
    AdminAuditLog.objects.create(
        action=AdminAuditLog.ACTION_GAME_ROLLED_BACK,
        object_type="game",
        object_id=candidate.game_id,
        after_data={"current_version_id": str(candidate.version_id)},
    )

    assert purge_expired_candidates(now=now) == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()


@pytest.mark.django_db
def test_terminal_state_save_stamps_terminal_at(tmp_path: Path) -> None:
    candidate = _candidate(
        tmp_path,
        GameVersionCandidate.STATUS_CANCELLED,
    )
    assert candidate.terminal_at is not None


@pytest.mark.django_db
def test_cancel_candidate_stamps_terminal_at(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_READY)
    assert candidate.terminal_at is None

    cancel_candidate(candidate)
    candidate.refresh_from_db()

    assert candidate.status == GameVersionCandidate.STATUS_CANCELLED
    assert candidate.terminal_at is not None


@pytest.mark.django_db
def test_reopened_candidate_clears_stale_terminal_at(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_CANCELLED)
    assert candidate.terminal_at is not None

    candidate.status = GameVersionCandidate.STATUS_READY
    candidate.save(update_fields=["status"])
    candidate.refresh_from_db()

    assert candidate.terminal_at is None


@pytest.mark.django_db
def test_terminal_candidate_cannot_accept_conflict_decisions(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_CANCELLED)

    with pytest.raises(SnapshotError, match="V_CANDIDATE_NOT_OPEN"):
        decide_conflict(candidate, key="missing", decision="keep")
