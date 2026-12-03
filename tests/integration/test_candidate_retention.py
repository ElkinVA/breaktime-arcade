"""Candidate/artifact retention fail-safe behavior."""

from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.catalog.models import Game, GameVersion, Genre
from apps.crm.models import AdminAuditLog
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services.retention import (
    cleanup_pipeline_retention,
    purge_expired_candidates,
)


def _candidate(tmp_path: Path, status: str) -> GameVersionCandidate:
    genre = Genre.objects.create(code=f"retention-{status}")
    game = Game.objects.create(
        technical_id=f"retention_{status}",
        host_label=f"retention-{status}",
        slug=f"retention-{status}",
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
    runtime = tmp_path / "candidate-runtime" / "retention" / version.runtime_hash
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
    GameVersionCandidate.objects.filter(pk=candidate.pk).update(
        updated_at=timezone.now() - timedelta(days=10)
    )
    return candidate


@override_settings(CANDIDATE_RETENTION_DAYS=0)
@pytest.mark.django_db
def test_candidate_retention_is_disabled_without_owner_term(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_CANCELLED)
    assert cleanup_pipeline_retention()["game_version_candidates"] == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=1)
@pytest.mark.django_db
def test_terminal_candidate_cleanup_is_idempotent_and_audited(
    tmp_path: Path, settings: object, django_capture_on_commit_callbacks: object
) -> None:
    settings.ZIP_CANDIDATE_RUNTIME_ROOT = str(tmp_path / "candidate-runtime")
    settings.ZIP_CANDIDATE_ASSET_ROOT = str(tmp_path / "candidate-assets")
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_CANCELLED)
    game_id = candidate.game_id
    version_id = candidate.version_id
    runtime = Path(candidate.private_runtime_path)
    with django_capture_on_commit_callbacks(execute=True):
        assert purge_expired_candidates() == 1
        assert purge_expired_candidates() == 0
    assert not GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert not GameVersion.objects.filter(pk=version_id).exists()
    assert not runtime.exists()
    assert AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_CANDIDATE_CLEANED,
        object_id=game_id,
    ).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=1)
@pytest.mark.django_db
def test_published_candidate_and_version_are_never_cleaned(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_PUBLISHED)
    assert purge_expired_candidates() == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()
    shutil.rmtree(Path(candidate.private_runtime_path), ignore_errors=True)


@override_settings(CANDIDATE_RETENTION_DAYS=1)
@pytest.mark.django_db
def test_current_version_is_never_cleaned_as_terminal_candidate(tmp_path: Path) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_CANCELLED)
    game = candidate.game
    game.current_version = candidate.version
    game.save(update_fields=["current_version"])

    assert purge_expired_candidates() == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=1)
@pytest.mark.django_db
def test_audited_publication_version_is_never_cleaned_as_terminal_candidate(
    tmp_path: Path,
) -> None:
    candidate = _candidate(tmp_path, GameVersionCandidate.STATUS_CANCELLED)
    AdminAuditLog.objects.create(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_type="game",
        object_id=candidate.game_id,
        after_data={"current_version_id": str(candidate.version_id)},
    )

    assert purge_expired_candidates() == 0
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert GameVersion.objects.filter(pk=candidate.version_id).exists()
