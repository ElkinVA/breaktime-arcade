"""Taxonomy deletion must not cascade through immutable version snapshots."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from django.db.models import ProtectedError
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone
from test_pipeline import _package, _run

from apps.accounts.models import StaffRole, User
from apps.catalog.models import (
    Game,
    GameTag,
    GameVersion,
    GameVersionAsset,
    GameVersionCatalog,
    GameVersionGenre,
    GameVersionTag,
    GameVersionTranslation,
    Genre,
    Tag,
)
from apps.crm.models import AdminAuditLog
from apps.i18n.models import Language
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services.publishing import publish_version
from apps.pipeline.services.retention import purge_expired_candidates
from apps.pipeline.services.rollback import rollback_version

PASSWORD = "correct horse battery staple"


@pytest.fixture
def pipeline_env(db, tmp_path, settings, inline_zip_worker):
    settings.MEDIA_ROOT = str(tmp_path / "media")
    settings.ZIP_UPLOADS_ROOT = str(tmp_path / "zip-uploads")
    settings.ZIP_ARTIFACTS_ROOT = str(tmp_path / "zip-artifacts")
    settings.ZIP_QUOTA_STATE_ROOT = str(tmp_path / "quota-state")
    settings.ZIP_PUBLIC_RUNTIME_ROOT = str(tmp_path / "runtime")
    settings.ZIP_CANDIDATE_RUNTIME_ROOT = str(tmp_path / "candidate-runtime")
    settings.ZIP_CANDIDATE_ASSET_ROOT = str(tmp_path / "candidate-assets")
    settings.ZIP_PIPELINE_STORAGE_ROOT = str(tmp_path / "store")
    Genre.objects.get_or_create(code="arcade")
    Language.objects.get_or_create(code="en", defaults={"name": "English"})
    yield tmp_path


def _staff(login: str) -> User:
    user = User.objects.create_user(
        login=login,
        password=PASSWORD,
        is_staff=True,
        crm_role=StaffRole.EDITOR,
    )
    User.objects.filter(pk=user.pk).update(totp_confirmed_at=timezone.now())
    user.refresh_from_db()
    return user


def _client(user: User) -> Client:
    client = Client()
    client.force_login(user)
    session = client.session
    session["ba_2fa_verified"] = True
    session.save()
    return client


def _delete_tag(client: Client, tag: Tag) -> str:
    response = client.post(reverse("crm:tag_delete", args=[tag.id]), follow=True)
    assert response.status_code == 200
    return response.content.decode()


def _delete_genre(client: Client, genre: Genre) -> str:
    response = client.post(reverse("crm:genre_delete", args=[genre.id]), follow=True)
    assert response.status_code == 200
    return response.content.decode()


def _assert_no_delete_audit(action: str, object_id: object) -> None:
    assert not AdminAuditLog.objects.filter(
        action=action,
        object_type="tag" if action == AdminAuditLog.ACTION_TAG_DELETED else "genre",
        object_id=object_id,
    ).exists()


@pytest.mark.django_db
def test_historical_tag_blocks_crm_delete_and_rollback_restores_it(
    pipeline_env: Path,
) -> None:
    """A. A tag removed from the active card remains protected by v1."""
    first = _run(pipeline_env, _package(version="1.0.0", tags=["reflex"]))
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    tag = Tag.objects.get(code="reflex")
    assert GameVersionTag.objects.filter(version=first.version, tag=tag).exists()

    second = _run(pipeline_env, _package(version="1.1.0", tags=[]))
    assert second.version is not None
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    assert not GameTag.objects.filter(game=game, tag=tag).exists()
    assert GameVersionTag.objects.filter(version=first.version, tag=tag).exists()

    editor = _staff("snapshot_tag_delete")
    body = _delete_tag(_client(editor), tag)

    assert Tag.objects.filter(pk=tag.pk).exists()
    assert "используется играми" in body
    assert GameVersionTag.objects.filter(version=first.version, tag=tag).exists()
    _assert_no_delete_audit(AdminAuditLog.ACTION_TAG_DELETED, tag.id)
    with pytest.raises(ProtectedError):
        Tag.objects.filter(pk=tag.pk).delete()

    assert rollback_version(game, first.version).ok
    game.refresh_from_db()
    assert GameTag.objects.filter(game=game, tag=tag).exists()


@pytest.mark.django_db
def test_historical_additional_genre_blocks_crm_delete_and_rollback_restores_it(
    pipeline_env: Path,
) -> None:
    """B. An additional genre only in v1 remains protected by v1."""
    arcade = Genre.objects.get(code="arcade")
    extra = Genre.objects.create(code="historical-extra")
    game = Game.objects.create(
        technical_id="test_game",
        host_label="test-game",
        slug="test-game",
        primary_genre=arcade,
        status=Game.STATUS_DRAFT,
    )
    game.additional_genres.add(extra)

    first = _run(pipeline_env, _package(version="1.0.0"))
    assert first.version is not None
    assert GameVersionGenre.objects.filter(version=first.version, genre=extra).exists()
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    game.additional_genres.remove(extra)
    second = _run(pipeline_env, _package(version="1.1.0"))
    assert second.version is not None
    assert not GameVersionGenre.objects.filter(version=second.version, genre=extra).exists()
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    assert not game.additional_genres.filter(pk=extra.pk).exists()
    assert GameVersionGenre.objects.filter(version=first.version, genre=extra).exists()

    editor = _staff("snapshot_genre_delete")
    body = _delete_genre(_client(editor), extra)

    assert Genre.objects.filter(pk=extra.pk).exists()
    assert "используется играми" in body
    assert GameVersionGenre.objects.filter(version=first.version, genre=extra).exists()
    _assert_no_delete_audit(AdminAuditLog.ACTION_GENRE_DELETED, extra.id)
    with pytest.raises(ProtectedError):
        Genre.objects.filter(pk=extra.pk).delete()

    assert rollback_version(game, first.version).ok
    game.refresh_from_db()
    assert game.additional_genres.filter(pk=extra.pk).exists()


@pytest.mark.django_db
def test_unpublished_candidate_taxonomy_cannot_be_deleted(
    pipeline_env: Path,
) -> None:
    """C. A candidate snapshot protects taxonomy absent from the active card."""
    first = _run(pipeline_env, _package(version="1.0.0"))
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    extra = Genre.objects.create(code="candidate-extra")
    game.additional_genres.add(extra)
    second = _run(pipeline_env, _package(version="1.1.0", tags=["candidate-only"]))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    candidate_hash = candidate.effective_catalog_hash
    candidate_tag = Tag.objects.get(code="candidate-only")
    assert candidate_hash
    assert GameVersionTag.objects.filter(version=second.version, tag=candidate_tag).exists()
    assert GameVersionGenre.objects.filter(version=second.version, genre=extra).exists()

    # Neither taxonomy row is in the active projection anymore.
    game.additional_genres.remove(extra)
    assert not GameTag.objects.filter(game=game, tag=candidate_tag).exists()

    editor = _staff("snapshot_candidate_delete")
    client = _client(editor)
    tag_body = _delete_tag(client, candidate_tag)
    genre_body = _delete_genre(client, extra)

    assert Tag.objects.filter(pk=candidate_tag.pk).exists()
    assert Genre.objects.filter(pk=extra.pk).exists()
    assert "используется играми" in tag_body
    assert "используется играми" in genre_body
    assert GameVersionTag.objects.filter(version=second.version, tag=candidate_tag).exists()
    assert GameVersionGenre.objects.filter(version=second.version, genre=extra).exists()
    candidate.refresh_from_db()
    assert candidate.effective_catalog_hash == candidate_hash
    assert GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    _assert_no_delete_audit(AdminAuditLog.ACTION_TAG_DELETED, candidate_tag.id)
    _assert_no_delete_audit(AdminAuditLog.ACTION_GENRE_DELETED, extra.id)


@pytest.mark.django_db
def test_language_used_by_snapshot_translation_is_protected(
    pipeline_env: Path,
) -> None:
    """D. Language deletion cannot remove a saved version translation."""
    first = _run(pipeline_env, _package(version="1.0.0"))
    assert first.version is not None
    assert publish_version(first.game, first.version).ok  # type: ignore[arg-type]
    language = Language.objects.get(code="en")
    translation = GameVersionTranslation.objects.get(version=first.version, language=language)

    with pytest.raises(ProtectedError):
        language.delete()

    assert Language.objects.filter(pk=language.pk).exists()
    assert GameVersionTranslation.objects.filter(pk=translation.pk).exists()


@override_settings(CANDIDATE_RETENTION_DAYS=1)
@pytest.mark.django_db
def test_candidate_retention_still_removes_expired_snapshot_and_assets(
    pipeline_env: Path,
    settings: object,
    django_capture_on_commit_callbacks: object,
) -> None:
    """E. Retention still deletes a terminal unpublished version and its rows."""
    result = _run(pipeline_env, _package(version="1.0.0"))
    assert result.version is not None
    candidate = GameVersionCandidate.objects.get(version=result.version)
    version = result.version
    asset = GameVersionAsset.objects.filter(version=version).first()
    assert asset is not None
    asset_path = Path(asset.file.path)
    assert asset_path.is_file()
    private_runtime = Path(candidate.private_runtime_path)
    assert private_runtime.is_dir()

    GameVersionCandidate.objects.filter(pk=candidate.pk).update(
        status=GameVersionCandidate.STATUS_CANCELLED,
        terminal_at=timezone.now() - timedelta(days=10),
        updated_at=timezone.now() - timedelta(days=10),
    )

    settings.ZIP_CANDIDATE_RUNTIME_ROOT = str(pipeline_env / "candidate-runtime")
    settings.ZIP_CANDIDATE_ASSET_ROOT = str(pipeline_env / "candidate-assets")
    with django_capture_on_commit_callbacks(execute=True):
        assert purge_expired_candidates() == 1

    assert not GameVersionCandidate.objects.filter(pk=candidate.pk).exists()
    assert not GameVersion.objects.filter(pk=version.pk).exists()
    assert not GameVersionCatalog.objects.filter(version_id=version.pk).exists()
    assert not GameVersionTranslation.objects.filter(version_id=version.pk).exists()
    assert not GameVersionGenre.objects.filter(version_id=version.pk).exists()
    assert not GameVersionTag.objects.filter(version_id=version.pk).exists()
    assert not GameVersionAsset.objects.filter(version_id=version.pk).exists()
    assert not asset_path.exists()
    assert not private_runtime.exists()
