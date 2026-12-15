"""Draft isolation and candidate materialization integration coverage."""

from __future__ import annotations

import importlib
from pathlib import Path
from urllib.parse import urlparse

import pytest
from django.apps import apps as django_apps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import DatabaseError, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import empty
from publish_fixtures import mark_reviewed
from test_pipeline import _package, _run

from apps.catalog.models import (
    Game,
    GameTranslation,
    GameVersion,
    GameVersionAsset,
    GameVersionCatalog,
    GameVersionGenre,
    GameVersionTag,
    GameVersionTranslation,
    Genre,
)
from apps.i18n.models import Language
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services import publishing
from apps.pipeline.services.candidate_runtime import draft_runtime_url, make_token
from apps.pipeline.services.publishing import publish_version
from apps.pipeline.services.rollback import rollback_version
from apps.pipeline.services.snapshot import (
    MaterializationError,
    decide_conflict,
    effective_catalog_hash,
)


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
    default_storage._wrapped = empty
    Genre.objects.get_or_create(code="arcade")
    Language.objects.get_or_create(code="en", defaults={"name": "English"})
    yield tmp_path
    default_storage._wrapped = empty


def _candidate_for(game: Game) -> GameVersionCandidate:
    candidate = GameVersionCandidate.objects.filter(game=game).order_by("-created_at").first()
    assert candidate is not None
    return candidate


@pytest.mark.django_db
def test_published_update_is_candidate_and_does_not_touch_active_projection(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    old_current = game.current_version_id
    old_name = game.translations.get().name
    old_assets = list(game.assets.values_list("id", flat=True))

    second = _run(pipeline_env, _package(version="1.1.0", name="Renamed Game"))

    assert second.status == "updated"
    assert second.version is not None and second.version.id != first.version.id
    candidate = _candidate_for(game)
    assert candidate.version_id == second.version.id
    assert candidate.status in {
        GameVersionCandidate.STATUS_READY,
        GameVersionCandidate.STATUS_VALIDATED,
    }
    game.refresh_from_db()
    assert game.current_version_id == old_current
    assert game.translations.get().name == old_name
    assert list(game.assets.values_list("id", flat=True)) == old_assets
    assert GameVersion.objects.filter(game=game).count() == 2
    assert second.version.runtime_hash
    assert candidate.private_runtime_path
    assert "candidate-runtime" in candidate.private_runtime_path


@pytest.mark.django_db
def test_new_game_is_identity_only_and_not_public_before_publish(
    pipeline_env: Path,
) -> None:
    result = _run(pipeline_env, _package(name="Draft Name"))
    assert result.game is not None and result.version is not None
    game = result.game
    game.refresh_from_db()
    assert game.status == Game.STATUS_DRAFT
    assert game.current_version_id is None
    assert game.translations.count() == 0
    assert game.assets.count() == 0
    candidate = GameVersionCandidate.objects.get(version=result.version)
    assert candidate.status == GameVersionCandidate.STATUS_READY
    assert candidate.version.catalog_translations.get().name == "Draft Name"

    public = Client()
    assert public.get(reverse("catalog:game_detail", args=[game.slug])).status_code == 404
    assert "Draft Name" not in public.get(reverse("catalog:game_list")).content.decode()


@pytest.mark.django_db
def test_candidate_snapshot_rows_are_immutable(pipeline_env: Path) -> None:
    result = _run(pipeline_env, _package())
    assert result.version is not None
    catalog = result.version.catalog
    catalog.catalog_hash = "0" * 64
    with pytest.raises(ValidationError, match="immutable"):
        catalog.save()
    translation = result.version.catalog_translations.get()
    translation.name = "Tampered"
    with pytest.raises(ValidationError, match="immutable"):
        translation.save()

    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        GameVersionCatalog.objects.filter(pk=catalog.pk).update(accent_color="#000000")
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        GameVersionTranslation.objects.filter(pk=translation.pk).update(name="Bulk")
    tag = result.version.catalog_tags.first()
    assert tag is not None
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        GameVersionTag.objects.filter(pk=tag.pk).update(tag_id=tag.tag_id)
    asset = result.version.catalog_assets.first()
    assert asset is not None
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        GameVersionAsset.objects.filter(pk=asset.pk).update(sort_order=99)
    genre_link = GameVersionGenre.objects.create(
        version=result.version,
        genre=result.game.primary_genre if result.game else Genre.objects.get(code="arcade"),
    )
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        GameVersionGenre.objects.filter(pk=genre_link.pk).update(genre_id=genre_link.genre_id)


@pytest.mark.django_db
def test_publishing_candidate_materializes_snapshot_and_status_policy(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok

    hidden = _run(pipeline_env, _package(version="1.1.0", name="Hidden Update"))
    assert hidden.version is not None
    game.refresh_from_db()
    game.status = Game.STATUS_HIDDEN
    game.save(update_fields=["status"])
    # A hidden update remains hidden even after publication.
    assert publish_version(game, hidden.version).ok
    game.refresh_from_db()
    assert game.status == Game.STATUS_HIDDEN
    assert game.current_version_id == hidden.version.id
    assert game.translations.get().name == "Hidden Update"

    public = _run(pipeline_env, _package(version="1.2.0", name="Public Update"))
    assert public.version is not None
    assert publish_version(game, public.version, publish_publicly=True).ok
    game.refresh_from_db()
    assert game.status == Game.STATUS_PUBLISHED
    assert game.current_version_id == public.version.id


@pytest.mark.django_db
def test_candidate_runtime_and_assets_are_private_and_public_card_is_unchanged(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    old_name = game.translations.get().name

    second = _run(pipeline_env, _package(version="1.1.0", name="Renamed Game"))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    assert candidate.status == GameVersionCandidate.STATUS_READY

    # The candidate runtime was never copied under the public runtime root.
    public_runtime = pipeline_env / "runtime" / "test-game" / second.version.runtime_hash
    assert not public_runtime.exists()
    private_runtime = Path(candidate.private_runtime_path)
    assert private_runtime.is_dir()
    assert pipeline_env / "candidate-runtime" in private_runtime.parents

    # Candidate assets are private and cannot be reached through MEDIA_URL.
    asset = second.version.catalog_assets.first()
    assert asset is not None
    assert pipeline_env / "candidate-assets" in Path(asset.file.path).parents

    public = Client()
    detail = public.get(reverse("catalog:game_detail", args=[game.slug]))
    assert detail.status_code == 200
    assert old_name in detail.content.decode()
    assert "Renamed Game" not in detail.content.decode()
    listing = public.get(reverse("catalog:game_list"), {"q": "Renamed"})
    assert listing.status_code == 200
    assert "Renamed Game" not in listing.content.decode()
    sitemap = public.get("/en/sitemap.xml")
    assert sitemap.status_code == 200
    assert "Renamed Game" not in sitemap.content.decode()

    token = make_token(candidate)
    runtime_path = reverse("candidate_runtime", args=[candidate.id, token, "index.html"])
    portal_denied = public.get(runtime_path)
    assert portal_denied.status_code == 404
    preview_host = settings.CANDIDATE_PREVIEW_HOST
    denied = public.get(
        reverse("candidate_runtime", args=[candidate.id, "invalid", "index.html"]),
        HTTP_HOST=preview_host,
    )
    assert denied.status_code == 403
    allowed = public.get(runtime_path, HTTP_HOST=preview_host)
    assert allowed.status_code == 200
    assert allowed["Cache-Control"] == "private, no-store"
    assert "noindex" in allowed["X-Robots-Tag"]
    assert f"frame-ancestors {settings.PORTAL_ORIGIN}" in allowed["Content-Security-Policy"]
    assert allowed["Referrer-Policy"] == "no-referrer"
    assert "X-Frame-Options" not in allowed
    relative_asset = reverse(
        "candidate_runtime",
        args=[candidate.id, token, "js/ba-sdk.js"],
    )
    assert public.get(relative_asset, HTTP_HOST=preview_host).status_code == 200

    # Pre-persist autotest also uses a private ticket, not a public game URL.
    draft_url = urlparse(draft_runtime_url(second.version.runtime_hash, "test-game"))
    assert draft_url.hostname == settings.CANDIDATE_PREVIEW_HOST
    draft_asset = public.get(draft_url.path, HTTP_HOST=preview_host)
    assert draft_asset.status_code == 200
    assert draft_asset["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
def test_candidate_effective_hash_detects_live_override_change_and_conflict_decision(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    translation = game.translations.get()
    translation.overridden_fields = ["name"]
    translation.save(update_fields=["overridden_fields"])

    second = _run(pipeline_env, _package(version="1.1.0", name="Renamed Game"))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    assert candidate.gate_snapshot["conflicts"]
    assert any(
        item["scope"] == "translation:en" and item["field"] == "name"
        for item in candidate.gate_snapshot["conflicts"]
    )

    # A live CRM override changes the frozen effective hash.
    decide_conflict(candidate, key="translation:en:name", decision="keep")
    candidate.refresh_from_db()
    assert candidate.status == GameVersionCandidate.STATUS_READY
    game.overridden_fields = ["accent_color"]
    game.accent_color = "#000000"
    game.save(update_fields=["overridden_fields", "accent_color"])

    blocked = publish_version(game, second.version)
    assert not blocked.ok
    assert blocked.reason == "V_CANDIDATE_OVERRIDE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id

    # Re-freezing the decision recomputes the hash against the live override.
    decide_conflict(candidate, key="translation:en:name", decision="keep")
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    assert game.current_version_id == second.version.id
    assert game.translations.get().name == "Test Game"
    assert game.accent_color == "#000000"


@pytest.mark.django_db
def test_cancel_and_force_cannot_bypass_candidate_gate(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    second = _run(pipeline_env, _package(version="1.1.0", name="Not Published"))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    candidate.status = GameVersionCandidate.STATUS_VALIDATED
    candidate.save(update_fields=["status"])

    forced = publish_version(game, second.version, force=True)
    assert not forced.ok
    assert forced.reason in {
        "V_CANDIDATE_NOT_READY",
        "V_CANDIDATE_CONFLICT_UNRESOLVED",
    }
    game.refresh_from_db()
    assert game.current_version_id == first.version.id

    from apps.pipeline.services.snapshot import cancel_candidate

    cancel_candidate(candidate)
    candidate.refresh_from_db()
    assert candidate.status == GameVersionCandidate.STATUS_CANCELLED
    assert not publish_version(game, second.version, force=True).ok
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_rollback_uses_current_override_flags_not_historical_snapshot(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    translation = game.translations.get()
    translation.overridden_fields = ["name"]
    translation.name = "Current CRM Name"
    translation.save(update_fields=["overridden_fields", "name"])

    second = _run(pipeline_env, _package(version="1.1.0", name="Second Version Name"))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    decide_conflict(candidate, key="translation:en:name", decision="keep")
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    assert game.translations.get().name == "Current CRM Name"

    translation = game.translations.get()
    translation.name = "Newer CRM Name"
    translation.save(update_fields=["name"])
    assert rollback_version(game, first.version).ok
    game.refresh_from_db()
    assert game.current_version_id == first.version.id
    assert game.translations.get().name == "Newer CRM Name"


@pytest.mark.django_db
def test_legacy_snapshot_publication_fails_closed(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    legacy = GameVersion.objects.create(
        game=game,
        semver="1.1.0",
        package_hash="a" * 64,
        runtime_hash="b" * 64,
        sdk_version="1.1.0",
        size_bytes=1024,
        manifest={"id": game.technical_id, "version": "1.1.0"},
        supported_languages=["en"],
        validation_report={"ok": True, "summary": {"blocker": 0}},
        e2e_report={"passed": True},
    )
    GameVersionCatalog.objects.create(
        version=legacy,
        primary_genre=game.primary_genre,
        catalog_hash="c" * 64,
        legacy_snapshot=True,
    )
    mark_reviewed(legacy)
    result = publish_version(game, legacy)
    assert not result.ok
    assert result.reason == "V_LEGACY_SNAPSHOT_INCOMPLETE"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_legacy_backfill_gives_full_snapshot_only_to_current_version(
    pipeline_env: Path,
) -> None:
    genre = Genre.objects.get(code="arcade")
    game = Game.objects.create(
        technical_id="legacy_game",
        host_label="legacy-game",
        slug="legacy-game",
        primary_genre=genre,
        status=Game.STATUS_PUBLISHED,
        published_at=timezone.now(),
    )
    old = GameVersion.objects.create(
        game=game,
        semver="0.9.0",
        package_hash="1" * 64,
        runtime_hash="2" * 64,
        sdk_version="1.1.0",
        size_bytes=100,
        manifest={"id": game.technical_id, "version": "0.9.0"},
        supported_languages=["en"],
    )
    current = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="3" * 64,
        runtime_hash="4" * 64,
        sdk_version="1.1.0",
        size_bytes=100,
        manifest={"id": game.technical_id, "version": "1.0.0"},
        supported_languages=["en"],
    )
    game.current_version = current
    game.save(update_fields=["current_version"])

    migration = importlib.import_module("apps.catalog.migrations.0014_backfill_version_snapshots")
    migration.forward(django_apps, None)
    migration.forward(django_apps, None)  # repeatable

    game.refresh_from_db()
    assert game.current_version_id == current.id
    assert GameVersionCatalog.objects.get(version=old).legacy_snapshot is True
    assert GameVersionCatalog.objects.get(version=current).legacy_snapshot is False
    assert old.catalog_translations.count() == 0
    assert old.catalog_assets.count() == 0


@pytest.mark.django_db
def test_legacy_backfill_keeps_draft_newest_version_publishable(pipeline_env: Path) -> None:
    genre = Genre.objects.get(code="arcade")
    game = Game.objects.create(
        technical_id="draft_legacy_game",
        host_label="draft-legacy-game",
        slug="draft-legacy-game",
        primary_genre=genre,
        status=Game.STATUS_DRAFT,
    )
    old = GameVersion.objects.create(
        game=game,
        semver="0.9.0",
        package_hash="5" * 64,
        runtime_hash="6" * 64,
        sdk_version="1.1.0",
        size_bytes=100,
        manifest={"id": game.technical_id, "version": "0.9.0"},
        supported_languages=["en"],
    )
    newest = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="7" * 64,
        runtime_hash="8" * 64,
        sdk_version="1.1.0",
        size_bytes=100,
        manifest={"id": game.technical_id, "version": "1.0.0"},
        supported_languages=["en"],
        validation_report={"ok": True, "summary": {"blocker": 0}},
        e2e_report={"passed": True},
    )

    migration = importlib.import_module("apps.catalog.migrations.0014_backfill_version_snapshots")
    migration.forward(django_apps, None)

    assert GameVersionCatalog.objects.get(version=old).legacy_snapshot is True
    assert GameVersionCatalog.objects.get(version=newest).legacy_snapshot is False
    mark_reviewed(newest)
    assert publish_version(game, newest).ok


@pytest.mark.django_db
def test_slug_collision_keeps_current_version(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    other = Game.objects.create(
        technical_id="other_game",
        host_label="other-game",
        slug="other-game",
        primary_genre=game.primary_genre,
        status=Game.STATUS_PUBLISHED,
        published_at=timezone.now(),
    )
    french = Language.objects.get(code="fr")
    GameTranslation.objects.create(
        game=other,
        language=french,
        name="Other",
        slug=game.slug,
        short_description="Other",
        description="Other",
    )

    second = _run(pipeline_env, _package(version="1.1.0", name="Collision"))
    assert second.version is not None
    # Add a new snapshot translation row (an INSERT, not an UPDATE) whose slug
    # will collide only when the active projection is materialized.
    GameVersionTranslation.objects.create(
        version=second.version,
        language=french,
        name="Collision",
        slug=game.slug,
        short_description="Collision",
        description="Collision",
    )
    candidate = GameVersionCandidate.objects.get(version=second.version)
    candidate.effective_catalog_hash = effective_catalog_hash(game, second.version, candidate)
    candidate.save(update_fields=["effective_catalog_hash"])
    result = publish_version(game, second.version)
    assert not result.ok
    assert result.reason == "V_SLUG_CONFLICT"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id
    assert game.translations.get().name == "Test Game"


@pytest.mark.django_db
def test_runtime_promotion_failure_keeps_current_version(
    pipeline_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    second = _run(pipeline_env, _package(version="1.1.0"))
    assert second.version is not None

    def fail_promotion(*args, **kwargs):
        raise MaterializationError("V_RUNTIME_UNAVAILABLE")

    monkeypatch.setattr(publishing, "promote_candidate_runtime", fail_promotion)
    result = publish_version(game, second.version)
    assert not result.ok
    assert result.reason == "V_RUNTIME_UNAVAILABLE"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_missing_candidate_hash_fails_closed(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    second = _run(pipeline_env, _package(version="1.1.0"))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    candidate.effective_catalog_hash = ""
    candidate.save(update_fields=["effective_catalog_hash"])
    result = publish_version(game, second.version)
    assert not result.ok
    assert result.reason == "V_CANDIDATE_OVERRIDE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_missing_snapshot_catalog_fails_closed_on_publish(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    GameVersionCatalog.objects.filter(version=first.version).delete()
    result = publish_version(game, first.version)
    assert not result.ok
    assert result.reason == "V_SNAPSHOT_HASH_MISSING"
    game.refresh_from_db()
    assert game.current_version_id is None


@pytest.mark.django_db
def test_missing_snapshot_catalog_fails_closed_on_rollback(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    second = _run(pipeline_env, _package(version="1.1.0"))
    assert second.version is not None
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    GameVersionCatalog.objects.filter(version=first.version).delete()
    result = rollback_version(game, first.version)
    assert not result.ok
    assert result.reason == "V_SNAPSHOT_HASH_MISSING"
    game.refresh_from_db()
    assert game.current_version_id == second.version.id


@pytest.mark.django_db
def test_hash_detects_live_tags_and_assets_override_changes(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    tags_candidate = _run(pipeline_env, _package(version="1.1.0", name="Tags"))
    assert tags_candidate.version is not None
    game.overridden_fields = ["tags"]
    game.save(update_fields=["overridden_fields"])
    blocked = publish_version(game, tags_candidate.version)
    assert not blocked.ok
    assert blocked.reason == "V_CANDIDATE_OVERRIDE_CHANGED"

    game.overridden_fields = ["assets"]
    game.save(update_fields=["overridden_fields"])
    blocked = publish_version(game, tags_candidate.version)
    assert not blocked.ok
    assert blocked.reason == "V_CANDIDATE_OVERRIDE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_snapshot_materializes_additional_genres_and_rollback_restores_them(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    extra = Genre.objects.create(code="extra-genre")
    game.additional_genres.add(extra)
    second = _run(pipeline_env, _package(version="1.1.0", name="Genre Update"))
    assert second.version is not None
    assert list(second.version.catalog_genres.values_list("genre__code", flat=True)) == [
        "extra-genre"
    ]
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    assert list(game.additional_genres.values_list("code", flat=True)) == ["extra-genre"]

    from apps.catalog.services.catalog import filter_games, parse_filters

    assert filter_games(parse_filters({"genre": "extra-genre"})).filter(pk=game.pk).exists()

    assert rollback_version(game, first.version).ok
    game.refresh_from_db()
    assert not game.additional_genres.exists()


@pytest.mark.django_db
def test_hash_and_publish_reject_tampered_or_missing_candidate_asset(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    second = _run(pipeline_env, _package(version="1.1.0"))
    assert second.version is not None
    asset = second.version.catalog_assets.first()
    assert asset is not None
    Path(asset.file.path).write_bytes(b"tampered")
    result = publish_version(game, second.version)
    assert not result.ok
    assert result.reason == "V_ASSET_HASH_MISMATCH"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_hash_detects_snapshot_relation_row_added_after_freeze(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()

    second = _run(pipeline_env, _package(version="1.1.0"))
    assert second.version is not None
    from apps.catalog.models import Tag

    extra = Tag.objects.create(code="extra")
    GameVersionTag.objects.create(version=second.version, tag=extra)
    result = publish_version(game, second.version)
    assert not result.ok
    assert result.reason == "V_CANDIDATE_OVERRIDE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_conflict_decisions_change_effective_hash(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    translation = game.translations.get()
    translation.overridden_fields = ["name"]
    translation.save(update_fields=["overridden_fields"])

    second = _run(pipeline_env, _package(version="1.1.0", name="Decision"))
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    before = candidate.effective_catalog_hash
    decide_conflict(candidate, key="translation:en:name", decision="accept_package")
    candidate.refresh_from_db()
    assert candidate.effective_catalog_hash != before


@pytest.mark.django_db
def test_scheduled_zip_update_retains_live_game_until_due(pipeline_env: Path) -> None:
    from datetime import timedelta
    from uuid import uuid4

    from test_publish_gate_hardening import _staff_client

    from apps.pipeline.models import GameScheduledPublication
    from apps.pipeline.services.scheduling import claim_due, execute_claim

    owner, _ = _staff_client()
    initial = _run(pipeline_env, _package())
    game = initial.game
    assert publish_version(game, initial.version).ok
    before = game.translations.get().name
    update = _run(pipeline_env, _package(version="1.1.0", name="Scheduled Release"))
    due = timezone.now() + timedelta(hours=1)
    expected = publishing.ExpectedPublishState(
        str(initial.version.id), game.leaderboard_epoch, str(update.version.id)
    )
    result = publishing.schedule_publish(
        game, update.version, due, actor=owner, expected_state=expected, idempotency_key=uuid4()
    )
    assert result.ok, result.reason
    assert not claim_due(timezone.now())
    game.refresh_from_db()
    assert game.current_version_id == initial.version.id
    assert game.translations.get().name == before
    [claim] = claim_due(due)
    execute_claim(*claim, due)
    row = GameScheduledPublication.objects.get()
    assert row.status == "published", row.result_reason
    game.refresh_from_db()
    assert game.current_version_id == update.version.id
    assert game.translations.get().name == "Scheduled Release"


@pytest.mark.django_db
def test_signed_preview_stays_in_one_bundle_and_storage_tree(pipeline_env, settings):
    from apps.pipeline.services.candidate_runtime import (
        draft_runtime_file,
        make_draft_token,
        validate_draft_token,
    )

    digest = "a" * 64

    def payload(**options):
        return validate_draft_token(make_draft_token(digest, "test-game", **options))

    for root in [settings.ZIP_CANDIDATE_RUNTIME_ROOT, settings.ZIP_PUBLIC_RUNTIME_ROOT]:
        target = Path(root) / "test-game" / digest
        target.mkdir(parents=True)
        (target / "index.html").write_text("game")
        (target.parent / "other.html").write_text("other")
    assert draft_runtime_file(payload(), "../other.html") is None
    for stored in (True, False):
        path = draft_runtime_file(payload(stored_runtime=stored), "index.html")
        assert path is not None
        expected = (
            settings.ZIP_PUBLIC_RUNTIME_ROOT if stored else settings.ZIP_CANDIDATE_RUNTIME_ROOT
        )
        assert path == Path(expected) / "test-game" / digest / "index.html"
        assert payload(stored_runtime=stored, ttl=-1) is None


@pytest.mark.django_db
@pytest.mark.parametrize("published", [False, True])
def test_browser_import_can_read_only_signed_version_before_publish(
    pipeline_env, monkeypatch, settings, published
):
    from apps.pipeline.services import importer
    from apps.pipeline.services.browser_autotest import BrowserAutotestResult

    first = _run(pipeline_env, _package())
    game = first.game
    if published:
        assert publish_version(game, first.version).ok
    game.refresh_from_db()
    before = game.current_version_id
    settings.BROWSER_AUTOTEST_ENABLED = True
    seen = []

    def preview(**kwargs):
        url = urlparse(kwargs["runtime_url"])
        assert url.hostname == settings.CANDIDATE_PREVIEW_HOST
        assert url.path.startswith("/candidate-runtime/" if published else "/draft-runtime/")
        client = Client()
        response = client.get(url.path, HTTP_HOST=url.hostname)
        assert response.status_code == 200
        assert b"html" in b"".join(response.streaming_content).lower()
        assert response["Cache-Control"] == "private, no-store"
        assert response["Referrer-Policy"] == "no-referrer"
        assert client.get(url.path).status_code == 404
        seen.append(url.path)
        return BrowserAutotestResult(
            passed=True, report={"passed": True, "playwright": True, "runtime_url": url.geturl()}
        )

    monkeypatch.setattr(importer, "run_browser_autotest", preview)
    second = _run(pipeline_env, _package(version="1.1.0", name="New Draft"))
    assert second.version is not None and len(seen) == 1
    assert seen[0] not in str(second.version.e2e_report)
    game.refresh_from_db()
    assert game.current_version_id == before
