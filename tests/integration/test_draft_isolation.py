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
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import empty
from publish_fixtures import mark_reviewed
from test_pipeline import _package, _run

from apps.catalog.models import Game, GameTranslation, GameVersion, GameVersionCatalog, Genre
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
    GameTranslation.objects.create(
        game=other,
        language=Language.objects.get(code="en"),
        name="Other",
        slug="collision",
        short_description="Other",
        description="Other",
    )

    second = _run(pipeline_env, _package(version="1.1.0", name="Collision"))
    assert second.version is not None
    second.version.catalog_translations.update(slug="collision")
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
