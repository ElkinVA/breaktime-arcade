"""Integration coverage for the ZIP → card/version → publish pipeline."""

from __future__ import annotations

import io
import json
import os
import stat
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.core.files.storage import default_storage
from django.db import IntegrityError, connections
from django.test import override_settings
from django.utils import timezone
from django.utils.functional import empty
from PIL import Image
from publish_fixtures import attach_snapshot
from publish_fixtures import mark_reviewed as _mark_reviewed

from apps.catalog.models import Game, GameVersion, Genre, Tag
from apps.i18n.models import Language
from apps.pipeline.models import GameImportDraft, GameVersionCandidate, ZipExtractionJob
from apps.pipeline.services import importer
from apps.pipeline.services.importer import import_package
from apps.pipeline.services.publishing import (
    EPOCH_DECISION_NEW,
    autotest_passed,
    publish_version,
    schedule_publish,
)
from apps.pipeline.services.rollback import rollback_version
from apps.pipeline.services.worker import cleanup_expired_jobs, cleanup_upload_jobs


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


def _png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1280, 720), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _manifest(
    *,
    version: str = "1.0.0",
    name: str = "Test Game",
    genre: str = "arcade",
    tags: list[str] | None = None,
) -> dict[str, object]:
    return {
        "cartridge": 1,
        "id": "test_game",
        "version": version,
        "sdkVersion": "^1.0",
        "protocol": 1,
        "name": name,
        "entry": "index.html",
        "genre": genre,
        "tags": ["reflex"] if tags is None else tags,
        "supportedLanguages": ["en"],
        "defaultLanguage": "en",
        "mobileSupport": True,
        "orientation": "any",
        "estimatedPlayMinutes": 5,
        "theme": {"accent": "#39FF88"},
        "score": {
            "type": "integer",
            "unit": "points",
            "direction": "higher_is_better",
            "minValue": 0,
            "maxValue": 1000,
            "schemaVersion": 1,
        },
        "limits": {
            "minPlaytimeSeconds": 15,
            "maxSessionSeconds": 1800,
            "pauseOnBlur": True,
        },
        "capabilities": {
            "wasm": False,
            "pointerLock": False,
            "storage": "sdk",
            "externalOrigins": [],
        },
        "leaderboard": {"enabled": True, "claimedVerification": "client_reported"},
        "assets": {
            "cover": "assets/cover.png",
            "screenshots": ["assets/screen-1.png", "assets/screen-2.png"],
            "critical": [
                "index.html",
                "css/style.css",
                "js/ba-sdk.js",
                "js/rng.js",
                "js/game.js",
                "locales/en.json",
            ],
            "criticalPathBytes": 20000,
        },
        "credits": [{"author": "Test", "license": "CC0-1.0", "aiGenerated": True}],
    }


def _catalog(*, name: str = "Test Game") -> dict[str, object]:
    return {
        "name": name,
        "shortDescription": "Short description",
        "description": "D" * 300,
        "instructions": "Use the arrow keys",
        "controls": "Arrow keys",
        "seoTitle": name,
        "seoDescription": "Test game description",
        "coverAlt": "Cover alt",
        "screenshotAlts": ["Screenshot one", "Screenshot two"],
    }


def _package(
    *,
    version: str = "1.0.0",
    name: str = "Test Game",
    genre: str = "arcade",
    tags: list[str] | None = None,
    game_js: str = "var started = true;",
    extra: dict[str, bytes] | None = None,
    root_folder: str | None = None,
) -> bytes:
    manifest = _manifest(version=version, name=name, genre=genre, tags=tags)
    files: dict[str, bytes] = {
        "manifest.json": json.dumps(manifest).encode(),
        "index.html": (
            b'<!doctype html><html><head><link rel="stylesheet" href="css/style.css">'
            b'</head><body><script src="js/ba-sdk.js"></script>'
            b'<script src="js/rng.js"></script><script src="js/game.js"></script>'
            b"</body></html>"
        ),
        "css/style.css": b"body { margin: 0; }",
        "js/ba-sdk.js": b"/* BA-SDK MOCK - replaced by the platform */",
        "js/rng.js": b"var seeded = 1;",
        "js/game.js": game_js.encode(),
        "locales/en.json": json.dumps({"start": "START"}).encode(),
        "catalog/en.json": json.dumps(_catalog(name=name)).encode(),
        "assets/cover.png": _png((10, 20, 30)),
        "assets/screen-1.png": _png((40, 50, 60)),
        "assets/screen-2.png": _png((70, 80, 90)),
        "README.md": b"# Test Game\n",
        "SELF-CHECK.md": b"# Self check\n",
    }
    if extra:
        files.update(extra)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name_in_zip, payload in files.items():
            if root_folder:
                name_in_zip = f"{root_folder}/{name_in_zip}"
            archive.writestr(name_in_zip, payload)
    return buffer.getvalue()


def _official_sdk(env: Path) -> Path:
    sdk = env / "sdk" / "1.1.0" / "ba-sdk.js"
    sdk.parent.mkdir(parents=True, exist_ok=True)
    if not sdk.is_file():
        sdk.write_bytes(b"/* official SDK 1.1.0 */")
    return sdk


def _run(env: Path, data: bytes, *, reviewed: bool = True, **kwargs):
    _official_sdk(env)
    result = import_package(
        data,
        storage_root=env / "store",
        runtime_root=env / "runtime",
        sdk_root=env / "sdk",
        **kwargs,
    )
    if reviewed and result.version is not None:
        _mark_reviewed(result.version)
    return result


@pytest.mark.django_db
def test_valid_package_creates_card_version_and_runtime(pipeline_env: Path) -> None:
    data = _package()
    result = _run(pipeline_env, data)
    assert result.status == "created"
    assert result.ok
    assert result.game is not None and result.version is not None
    game = result.game
    version = result.version
    assert game.technical_id == "test_game"
    assert game.primary_genre.code == "arcade"
    assert Game.objects.count() == 1
    assert GameVersion.objects.count() == 1
    assert version.package_hash != version.runtime_hash
    assert version.sdk_version == "1.1.0"
    assert version.entry_path == "index.html"
    assert version.validation_report["ok"] is True
    assert version.e2e_report["passed"] is True
    assert version.injection_report["path"] == "js/ba-sdk.js"

    original = Path(result.draft.package_path)
    assert original.is_file()
    assert original.read_bytes() == data
    assert original.name == f"{version.package_hash}.zip"

    runtime_dir = Path(result.draft.runtime_path)
    assert runtime_dir.is_dir()
    assert "candidate-runtime" in str(runtime_dir)
    assert runtime_dir == Path(
        pipeline_env / "candidate-runtime" / "test-game" / version.runtime_hash
    )
    assert (runtime_dir / "index.html").is_file()
    official_sdk = _official_sdk(pipeline_env)
    assert (runtime_dir / "js" / "ba-sdk.js").read_bytes() == official_sdk.read_bytes()

    assert stat.S_IMODE(runtime_dir.stat().st_mode) == 0o700
    for path in runtime_dir.rglob("*"):
        expected = 0o700 if path.is_dir() else 0o600
        assert stat.S_IMODE(path.stat().st_mode) == expected, path

    # A new game is identity-only until the first version is explicitly
    # published; the package card is a private candidate snapshot.
    assert game.status == Game.STATUS_DRAFT
    assert game.current_version_id is None
    assert game.translations.count() == 0
    assert game.assets.count() == 0
    assert game.tag_links.count() == 0
    candidate = GameVersionCandidate.objects.get(version=version)
    assert candidate.status == GameVersionCandidate.STATUS_READY
    assert candidate.private_runtime_path == str(runtime_dir)
    assert version.catalog_translations.count() == 1
    assert version.catalog_translations.get().name == "Test Game"
    assert version.catalog_assets.count() == 3
    assert Tag.objects.filter(code="reflex").exists()
    assert result.draft.status == GameImportDraft.STATUS_IMPORTED

    job = ZipExtractionJob.objects.get(draft=result.draft)
    assert job.status == ZipExtractionJob.STATUS_COMPLETED
    assert job.queue == "zip"
    assert job.attempts == 1
    assert not (pipeline_env / "zip-uploads" / str(job.id)).exists()


@pytest.mark.django_db
def test_single_root_folder_is_supported(pipeline_env: Path) -> None:
    result = _run(pipeline_env, _package(root_folder="test_game-1.0.0"))

    assert result.status == "created"
    assert result.game is not None
    assert result.game.technical_id == "test_game"


@pytest.mark.django_db
def test_duplicate_package_is_idempotent(pipeline_env: Path) -> None:
    data = _package()
    first = _run(pipeline_env, data)
    second = _run(pipeline_env, data)

    assert first.status == "created"
    assert second.status == "duplicate"
    assert second.version is not None and first.version is not None
    assert second.version.pk == first.version.pk
    assert Game.objects.count() == 1
    assert GameVersion.objects.count() == 1
    assert any(item.code == "I_DUPLICATE_PACKAGE" for item in second.report.diagnostics)


@pytest.mark.django_db
def test_quota_exhaustion_is_non_destructive_for_published_version(
    pipeline_env: Path, settings
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    version = first.version
    assert publish_version(game, version).ok
    runtime_dir = Path(first.draft.runtime_path)
    runtime_files = {
        path.relative_to(runtime_dir).as_posix(): path.read_bytes()
        for path in runtime_dir.rglob("*")
        if path.is_file()
    }
    package_path = Path(first.draft.package_path)
    package_bytes = package_path.read_bytes()
    packages_before = sorted((pipeline_env / "store" / "packages").iterdir())

    settings.ZIP_STORAGE_QUOTA_BYTES = 1
    settings.ZIP_STORAGE_MIN_FREE_BYTES = 0
    settings.ZIP_QUOTA_STATE_ROOT = pipeline_env / "quota-state"

    second = _run(pipeline_env, _package(version="1.1.0"))

    assert second.status == "rejected"
    assert any(item.code == "X_STORAGE_QUOTA" for item in second.report.diagnostics)
    assert GameVersion.objects.filter(game=game).count() == 1
    game.refresh_from_db()
    assert game.current_version_id == version.id
    assert game.status == Game.STATUS_PUBLISHED
    assert package_path.read_bytes() == package_bytes
    assert sorted((pipeline_env / "store" / "packages").iterdir()) == packages_before
    assert {
        path.relative_to(runtime_dir).as_posix(): path.read_bytes()
        for path in runtime_dir.rglob("*")
        if path.is_file()
    } == runtime_files


@pytest.mark.django_db
def test_import_reserves_immutable_package_and_upload_source(
    pipeline_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apps.pipeline.services.quota import Reservation, StorageQuota

    calls: list[tuple[str, int]] = []
    original = StorageQuota.reserve

    def spy(self: StorageQuota, amount: int, *, reason: str = "") -> Reservation:
        calls.append((reason, amount))
        return original(self, amount, reason=reason)

    monkeypatch.setattr(StorageQuota, "reserve", spy)
    data = _package()
    result = _run(pipeline_env, data)

    assert result.status == "created"
    # Both copies written by the web import are reserved up front.
    assert ("package-import", len(data) * 2) in calls


@pytest.mark.django_db
def test_import_quota_counts_both_copies_and_rejects_before_writing(
    pipeline_env: Path, settings
) -> None:
    data = _package()
    # Room for one archive only: under-reserving a single copy would admit
    # this import and then write the second copy above the configured cap.
    settings.ZIP_STORAGE_QUOTA_BYTES = len(data) + len(data) // 2
    settings.ZIP_STORAGE_MIN_FREE_BYTES = 0
    settings.ZIP_QUOTA_STATE_ROOT = pipeline_env / "quota-state"

    result = _run(pipeline_env, data)

    assert result.status == "rejected"
    assert any(item.code == "X_STORAGE_QUOTA" for item in result.report.diagnostics)
    # Rejection is non-destructive: nothing was copied into the ZIP roots.
    assert not (pipeline_env / "store" / "packages").exists()
    assert not (pipeline_env / "zip-uploads").exists()
    assert Game.objects.count() == 0


@pytest.mark.django_db
def test_broker_failure_does_not_damage_published_version(pipeline_env: Path, monkeypatch) -> None:
    from apps.pipeline.services import extraction

    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    version = first.version
    assert publish_version(game, version).ok
    runtime_dir = Path(first.draft.runtime_path)
    runtime_before = {
        path.relative_to(runtime_dir).as_posix(): path.read_bytes()
        for path in runtime_dir.rglob("*")
        if path.is_file()
    }

    def unavailable(_job_id: str) -> str:
        raise RuntimeError("broker down")

    monkeypatch.setattr(extraction, "enqueue_extraction", unavailable)
    second = _run(pipeline_env, _package(version="1.1.0"))

    assert second.status == "rejected"
    assert any(item.code == "X_WORKER_UNAVAILABLE" for item in second.report.diagnostics)
    assert GameVersion.objects.filter(game=game).count() == 1
    game.refresh_from_db()
    assert game.current_version_id == version.id
    assert {
        path.relative_to(runtime_dir).as_posix(): path.read_bytes()
        for path in runtime_dir.rglob("*")
        if path.is_file()
    } == runtime_before


@pytest.mark.django_db
def test_duplicate_import_creates_no_additional_storage(pipeline_env: Path) -> None:
    data = _package()
    first = _run(pipeline_env, data)
    assert first.version is not None
    packages_before = sorted((pipeline_env / "store" / "packages").iterdir())
    runtimes_before = sorted((pipeline_env / "runtime").rglob("*"))

    second = _run(pipeline_env, data)

    assert second.status == "duplicate"
    assert second.version is not None and second.version.pk == first.version.pk
    assert GameVersion.objects.count() == 1
    assert sorted((pipeline_env / "store" / "packages").iterdir()) == packages_before
    assert sorted((pipeline_env / "runtime").rglob("*")) == runtimes_before


def test_cleanup_rerun_never_touches_published_artifacts(pipeline_env: Path) -> None:
    store = pipeline_env / "store"
    runtime = pipeline_env / "runtime"
    uploads = Path(settings.ZIP_UPLOADS_ROOT)
    artifacts = Path(settings.ZIP_ARTIFACTS_ROOT)
    (store / "packages").mkdir(parents=True, exist_ok=True)
    (runtime / "published").mkdir(parents=True, exist_ok=True)
    package = store / "packages" / "abc.zip"
    package.write_bytes(b"original")
    runtime_file = runtime / "published" / "index.html"
    runtime_file.write_bytes(b"published")
    abandoned = uploads / "00000000-0000-0000-0000-000000000001"
    abandoned.mkdir(parents=True)
    (abandoned / "source.zip").write_bytes(b"abandoned")
    os.utime(abandoned, (1_000_000, 1_000_000))
    expired = artifacts / "00000000-0000-0000-0000-000000000002"
    expired.mkdir(parents=True)
    os.utime(expired, (1_000_000, 1_000_000))

    first_uploads = cleanup_upload_jobs(uploads_root=uploads, staging_ttl=60, now=1_000_061)
    second_uploads = cleanup_upload_jobs(uploads_root=uploads, staging_ttl=60, now=1_000_061)
    first_artifacts = cleanup_expired_jobs(
        artifacts_root=artifacts, staging_ttl=60, completed_ttl=60, now=1_000_061
    )
    second_artifacts = cleanup_expired_jobs(
        artifacts_root=artifacts, staging_ttl=60, completed_ttl=60, now=1_000_061
    )

    assert first_uploads == {"removed": 1}
    assert second_uploads == {"removed": 0}
    assert first_artifacts["removed"] == 1
    assert second_artifacts["removed"] == 0
    assert package.read_bytes() == b"original"
    assert runtime_file.read_bytes() == b"published"


@pytest.mark.django_db
def test_reimport_preserves_crm_overrides_and_records_conflicts(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    game.overridden_fields = ["primary_genre"]
    game.save(update_fields=["overridden_fields"])
    translation = game.translations.get()
    translation.overridden_fields = ["name"]
    translation.save(update_fields=["overridden_fields"])
    Genre.objects.create(code="puzzle")

    updated = _run(
        pipeline_env,
        _package(version="1.1.0", name="Renamed Game", genre="puzzle"),
        target_game=game,
    )

    assert updated.status == "updated"
    assert updated.version is not None
    game.refresh_from_db()
    translation.refresh_from_db()
    assert game.primary_genre.code == "arcade"
    assert translation.name == "Test Game"
    assert GameVersion.objects.filter(game=game).count() == 2

    conflicts = updated.conflicts
    assert any(item["field"] == "primary_genre" for item in conflicts)
    assert any(item["scope"] == "translation:en" and item["field"] == "name" for item in conflicts)
    candidate = GameVersionCandidate.objects.get(version=updated.version)
    assert candidate.gate_snapshot["conflicts"]


@pytest.mark.django_db
def test_unsafe_path_is_rejected(pipeline_env: Path) -> None:
    data = _package(extra={"../evil.js": b"var evil = 1;"})
    result = _run(pipeline_env, data)

    assert result.status == "rejected"
    codes = {item.code for item in result.report.diagnostics}
    assert "V_PATH_TRAVERSAL" in codes
    assert Game.objects.count() == 0
    assert GameVersion.objects.count() == 0
    assert result.draft.status == GameImportDraft.STATUS_REJECTED
    assert result.draft.validation_report["ok"] is False


@pytest.mark.django_db
def test_forbidden_api_is_rejected(pipeline_env: Path) -> None:
    data = _package(game_js='eval("1 + 1");')
    result = _run(pipeline_env, data)

    assert result.status == "rejected"
    codes = {item.code for item in result.report.diagnostics}
    assert "V_FORBIDDEN_API" in codes
    assert Game.objects.count() == 0


@pytest.mark.django_db
def test_duplicate_semver_with_other_payload_is_rejected(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None
    second = _run(
        pipeline_env,
        _package(game_js="var changed = true;"),
        target_game=first.game,
    )

    assert second.status == "rejected"
    assert any(item.code == "V_VERSION_DUP" for item in second.report.diagnostics)
    assert GameVersion.objects.filter(game=first.game).count() == 1


@pytest.mark.django_db
def test_publish_and_rollback_switch_current_version(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    second = _run(pipeline_env, _package(version="1.1.0"), target_game=game)
    assert second.version is not None

    published_first = publish_version(game, first.version)
    assert published_first.ok
    game.refresh_from_db()
    assert game.current_version_id == first.version.id
    assert game.status == Game.STATUS_PUBLISHED
    published_at = game.published_at
    assert published_at is not None

    published_second = publish_version(game, second.version)
    assert published_second.ok
    game.refresh_from_db()
    assert game.current_version_id == second.version.id

    rolled_back = rollback_version(game, first.version)
    assert rolled_back.ok
    game.refresh_from_db()
    assert game.current_version_id == first.version.id
    assert game.status == Game.STATUS_PUBLISHED
    assert game.published_at == published_at


def _version_for(
    game: Game,
    semver: str,
    *,
    blockers: int = 0,
    autotest: bool = True,
    direction: str = "higher_is_better",
    schema_version: object = 1,
    reviewed: bool = True,
    runtime_hash: str = "8" * 64,
) -> GameVersion:
    version = GameVersion.objects.create(
        game=game,
        semver=semver,
        package_hash="9" * 64,
        runtime_hash=runtime_hash,
        sdk_version="1.1.0",
        size_bytes=1024,
        manifest={
            "id": game.technical_id,
            "score": {"direction": direction, "schemaVersion": schema_version},
        },
        supported_languages=["en"],
        validation_report={"ok": blockers == 0, "summary": {"blocker": blockers}},
        e2e_report={"passed": autotest},
    )
    attach_snapshot(version, game)
    if reviewed:
        _mark_reviewed(version)
    return version


@pytest.mark.django_db
def test_reimport_of_published_game_creates_candidate_without_mutation(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    version = first.version
    assert publish_version(game, version).ok
    game.refresh_from_db()
    fields_before = {
        field: getattr(game, field)
        for field in (
            "score_direction",
            "score_unit",
            "score_min_value",
            "score_max_value",
            "score_schema_version",
            "min_session_seconds",
            "max_session_seconds",
            "default_language",
            "verification_profile",
            "current_version_id",
            "status",
        )
    }
    translations_before = list(
        game.translations.order_by("language__code").values_list("language__code", "name")
    )
    tags_before = sorted(game.tag_links.values_list("id", "tag__code"))
    assets_before = sorted(game.assets.values_list("id", "file"))
    public_runtime_root = pipeline_env / "runtime"
    public_runtime_before = sorted(
        path.relative_to(public_runtime_root) for path in public_runtime_root.rglob("*")
    )

    second = _run(pipeline_env, _package(version="1.1.0", name="Renamed Game"))

    assert second.status == "updated"
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    assert candidate.status == GameVersionCandidate.STATUS_READY
    assert "candidate-runtime" in candidate.private_runtime_path
    game.refresh_from_db()
    assert {field: getattr(game, field) for field in fields_before} == fields_before
    assert (
        list(game.translations.order_by("language__code").values_list("language__code", "name"))
        == translations_before
    )
    assert sorted(game.tag_links.values_list("id", "tag__code")) == tags_before
    assert sorted(game.assets.values_list("id", "file")) == assets_before
    assert (
        sorted(path.relative_to(public_runtime_root) for path in public_runtime_root.rglob("*"))
        == public_runtime_before
    )
    assert GameVersion.objects.filter(game=game).count() == 2


@pytest.mark.parametrize("status", [Game.STATUS_HIDDEN, Game.STATUS_ARCHIVED])
@pytest.mark.django_db
def test_reimport_of_hidden_or_archived_game_creates_candidate(
    pipeline_env: Path, status: str
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.status = status
    game.save(update_fields=["status"])
    current_before = game.current_version_id
    name_before = game.translations.get().name

    second = _run(pipeline_env, _package(version="1.1.0", name="Renamed Game"))

    assert second.status == "updated"
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    assert candidate.status == GameVersionCandidate.STATUS_READY
    assert "candidate-runtime" in candidate.private_runtime_path
    game.refresh_from_db()
    assert game.status == status
    assert game.current_version_id == current_before
    assert game.translations.get().name == name_before
    assert GameVersion.objects.filter(game=game).count() == 2


@pytest.mark.django_db
def test_duplicate_reupload_of_published_game_stays_idempotent(
    pipeline_env: Path,
) -> None:
    data = _package()
    first = _run(pipeline_env, data)
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.refresh_from_db()
    current_before = game.current_version_id

    second = _run(pipeline_env, data)

    assert second.status == "duplicate"
    game.refresh_from_db()
    assert game.status == Game.STATUS_PUBLISHED
    assert game.current_version_id == current_before
    assert GameVersion.objects.filter(game=game).count() == 1


@pytest.mark.django_db
def test_publish_during_import_is_rechecked_under_lock(pipeline_env: Path, monkeypatch) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    real_build_runtime = importer.build_runtime
    published: list[bool] = []

    def build_after_publish(*args, **kwargs):
        if not published:
            assert publish_version(game, first.version).ok
            published.append(True)
        return real_build_runtime(*args, **kwargs)

    monkeypatch.setattr(importer, "build_runtime", build_after_publish)

    second = _run(pipeline_env, _package(version="1.1.0"))

    assert second.status == "updated"
    assert second.version is not None
    candidate = GameVersionCandidate.objects.get(version=second.version)
    assert candidate.status == GameVersionCandidate.STATUS_READY
    game.refresh_from_db()
    assert game.status == Game.STATUS_PUBLISHED
    assert game.current_version_id == first.version.id
    assert GameVersion.objects.filter(game=game).count() == 2


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_rollback_of_previously_published_static_version_stays_available(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version, force=True).ok
    replacement = _version_for(game, "2.0.0")
    assert publish_version(game, replacement, force=True).ok

    result = rollback_version(game, first.version)

    assert result.ok
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_rollback_rejects_never_published_version(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    candidate = _version_for(game, "2.0.0")

    result = rollback_version(game, candidate)

    assert not result.ok
    assert result.reason == "V_NOT_PUBLISHED"
    game.refresh_from_db()
    assert game.current_version_id == first.version.id


@pytest.mark.django_db
def test_rollback_rejects_validation_blockers(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    blocked = _version_for(game, "2.0.0", blockers=1)
    assert publish_version(game, blocked, force=True).ok
    assert publish_version(game, _version_for(game, "3.0.0")).ok

    result = rollback_version(game, blocked)

    assert not result.ok
    assert result.reason == "V_VALIDATION_BLOCKED"


@pytest.mark.django_db
def test_rollback_rejects_failed_autotest(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    failed = _version_for(game, "2.0.0", autotest=False)
    assert publish_version(game, failed, force=True).ok
    assert publish_version(game, _version_for(game, "3.0.0")).ok

    result = rollback_version(game, failed)

    assert not result.ok
    assert result.reason == "V_AUTOTEST_FAILED"


@pytest.mark.django_db
def test_rollback_rejects_changed_score_rules_without_decision(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    lower = _version_for(game, "2.0.0", direction="lower_is_better")
    assert publish_version(game, lower, epoch_decision=EPOCH_DECISION_NEW).ok
    assert publish_version(game, _version_for(game, "3.0.0"), epoch_decision=EPOCH_DECISION_NEW).ok

    result = rollback_version(game, lower)

    assert not result.ok
    assert result.reason == "V_EPOCH_DECISION_REQUIRED"


@pytest.mark.django_db
def test_rollback_preserves_hidden_status(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    second = _version_for(game, "2.0.0")
    assert publish_version(game, second).ok
    game.status = Game.STATUS_HIDDEN
    game.save(update_fields=["status"])

    result = rollback_version(game, first.version)

    assert result.ok
    game.refresh_from_db()
    assert game.current_version_id == first.version.id
    assert game.status == Game.STATUS_HIDDEN


@pytest.mark.django_db
def test_rollback_rejects_draft_game(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.status = Game.STATUS_DRAFT
    game.save(update_fields=["status"])

    result = rollback_version(game, first.version)

    assert not result.ok
    assert result.reason == "V_GAME_NOT_PUBLISHED"


@pytest.mark.django_db
def test_rollback_compares_rules_with_published_version_not_game_fields(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    lower = _version_for(game, "2.0.0", direction="lower_is_better")
    assert publish_version(game, lower, epoch_decision=EPOCH_DECISION_NEW).ok
    # An unpublished import may rewrite Game.score_* before publish; rollback
    # must still compare against the actual current version's rules.
    game.score_direction = "higher_is_better"
    game.save(update_fields=["score_direction"])

    result = rollback_version(game, first.version)

    assert not result.ok
    assert result.reason == "V_EPOCH_DECISION_REQUIRED"


@pytest.mark.django_db
def test_rollback_preserves_archived_status(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    assert publish_version(game, _version_for(game, "2.0.0")).ok
    game.status = Game.STATUS_ARCHIVED
    game.save(update_fields=["status"])

    result = rollback_version(game, first.version)

    assert result.ok
    game.refresh_from_db()
    assert game.status == Game.STATUS_ARCHIVED


@pytest.mark.django_db
def test_rollback_rejects_review_status(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    game.status = Game.STATUS_REVIEW
    game.save(update_fields=["status"])

    result = rollback_version(game, first.version)

    assert not result.ok
    assert result.reason == "V_GAME_NOT_PUBLISHED"


@pytest.mark.django_db
def test_rollback_rejects_version_from_another_game(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    foreign_game = Game.objects.create(
        technical_id="foreign_game",
        host_label="foreign-game.games.test",
        slug="foreign-game",
        primary_genre=game.primary_genre,
    )
    foreign = _version_for(foreign_game, "1.0.0")

    result = rollback_version(game, foreign)

    assert not result.ok
    assert result.reason == "V_VERSION_NOT_IN_GAME"


@pytest.mark.django_db
def test_rollback_normalizes_legacy_string_schema_version(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    assert publish_version(game, first.version).ok
    # The importer now rejects non-integer schemaVersion. This directly-created
    # legacy version exercises the defensive score_rules fallback (1), not the
    # importer contract.
    string_schema = _version_for(
        game, "2.0.0", schema_version="2", runtime_hash=first.version.runtime_hash
    )
    assert publish_version(game, string_schema).ok
    assert publish_version(game, _version_for(game, "3.0.0")).ok

    result = rollback_version(game, string_schema)

    assert result.ok


@pytest.mark.django_db
def test_integrity_error_from_concurrent_technical_id_is_distinct(
    pipeline_env: Path, monkeypatch
) -> None:
    def fake_persist(**_kwargs):
        raise IntegrityError(
            'duplicate key value violates unique constraint "catalog_game_technical_id_key"'
        )

    monkeypatch.setattr("apps.pipeline.services.importer._persist", fake_persist)

    result = _run(pipeline_env, _package())

    assert result.status == "rejected"
    assert any(item.code == "V_ID_CONFLICT" for item in result.report.diagnostics)
    assert all(item.code != "V_VERSION_DUP" for item in result.report.diagnostics)


@pytest.mark.django_db
def test_locked_existing_game_adopts_card_created_after_lookup(pipeline_env: Path) -> None:
    from apps.pipeline.services.importer import _locked_existing_game

    first = _run(pipeline_env, _package())
    assert first.game is not None
    game = first.game

    adopted = _locked_existing_game({"id": game.technical_id}, None, None)

    assert adopted is not None
    assert adopted.pk == game.pk


@pytest.mark.django_db(transaction=True)
def test_concurrent_same_package_import_creates_one_game(pipeline_env: Path) -> None:
    data = _package()
    _official_sdk(pipeline_env)
    results: list[object] = []
    errors: list[Exception] = []
    lock = threading.Lock()

    def worker() -> None:
        try:
            result = _run(pipeline_env, data)
        except Exception as exc:  # noqa: BLE001 - re-raised on the test thread
            with lock:
                errors.append(exc)
        else:
            with lock:
                results.append(result)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=90)

    assert not any(thread.is_alive() for thread in threads)
    if errors:
        raise errors[0]
    statuses = sorted(result.status for result in results)
    assert statuses == ["created", "duplicate"]
    assert Game.objects.filter(technical_id="test_game").count() == 1
    assert GameVersion.objects.filter(game__technical_id="test_game").count() == 1


@pytest.mark.django_db
def test_import_locks_the_technical_id(pipeline_env: Path, monkeypatch) -> None:
    from apps.pipeline.services import importer

    calls: list[str] = []
    real_lock = importer._lock_import

    def spy(technical_id: str) -> None:
        calls.append(technical_id)
        real_lock(technical_id)

    monkeypatch.setattr(importer, "_lock_import", spy)

    _run(pipeline_env, _package())

    assert calls == ["test_game"]


@pytest.mark.django_db
@override_settings(BROWSER_AUTOTEST_ENABLED=True)
def test_import_persists_browser_autotest_report(
    pipeline_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apps.pipeline.services import importer

    browser = SimpleNamespace(
        passed=True,
        report={
            "passed": True,
            "kind": "browser",
            "playwright": True,
            "checks": [{"name": "sdk_handshake", "passed": True}],
        },
    )
    monkeypatch.setattr(importer, "run_browser_autotest", lambda **kwargs: browser)

    result = _run(pipeline_env, _package())

    assert result.status == "created"
    assert result.version is not None
    assert result.version.e2e_report["playwright"] is True
    assert result.version.e2e_report["passed"] is True


@pytest.mark.django_db
@override_settings(BROWSER_AUTOTEST_ENABLED=True, PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_full_browser_autotest_flow_publishes_exact_candidate(
    pipeline_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apps.pipeline.services import importer

    def browser_result(**kwargs: object) -> SimpleNamespace:
        runtime_hash = str(kwargs["runtime_hash"])
        checks = [
            {"name": "portal_page", "passed": True, "detail": "status=200"},
            {"name": "sdk_handshake", "passed": True, "detail": "ba:hello received"},
            {"name": "page_errors", "passed": True, "detail": "0 page error(s)"},
        ]
        return SimpleNamespace(
            passed=True,
            report={
                "passed": True,
                "kind": "browser",
                "playwright": True,
                "generated_at": timezone.now().isoformat(),
                "runtime_hash": runtime_hash,
                "checks": checks,
                "errors": [],
            },
        )

    monkeypatch.setattr(importer, "run_browser_autotest", browser_result)

    result = _run(pipeline_env, _package())
    assert result.status == "created" and result.game is not None and result.version is not None
    _mark_reviewed(result.version)

    published = publish_version(result.game, result.version)

    assert published.ok, published.reason
    result.game.refresh_from_db()
    assert result.game.current_version_id == result.version.id


@pytest.mark.django_db
@override_settings(BROWSER_AUTOTEST_ENABLED=True, PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_import_with_failed_browser_report_is_not_publishable(
    pipeline_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apps.pipeline.services import importer

    browser = SimpleNamespace(
        passed=False,
        report={
            "passed": False,
            "kind": "browser",
            "playwright": True,
            "checks": [{"name": "sdk_handshake", "passed": False}],
        },
    )
    monkeypatch.setattr(importer, "run_browser_autotest", lambda **kwargs: browser)

    result = _run(pipeline_env, _package())
    assert result.status == "created" and result.game is not None and result.version is not None
    published = publish_version(result.game, result.version)

    assert not published.ok
    assert published.reason == "V_AUTOTEST_FAILED"


@pytest.mark.django_db
def test_schedule_publish_blocks_validation_errors(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None
    blocked = _version_for(first.game, "2.0.0", blockers=1)

    result = schedule_publish(first.game, blocked, timezone.now())

    assert not result.ok
    assert result.reason == "V_VALIDATION_BLOCKED"
    first.game.refresh_from_db()
    assert first.game.publish_at is None


@pytest.mark.django_db
def test_schedule_publish_blocks_failed_autotest(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None
    blocked = _version_for(first.game, "2.0.0", autotest=False)

    result = schedule_publish(first.game, blocked, timezone.now())

    assert not result.ok
    assert result.reason == "V_AUTOTEST_FAILED"
    first.game.refresh_from_db()
    assert first.game.publish_at is None


@pytest.mark.django_db
def test_publish_blocks_without_green_autotest(pipeline_env: Path) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    game = first.game
    blocked_version = GameVersion.objects.create(
        game=game,
        semver="2.0.0",
        package_hash="9" * 64,
        runtime_hash="8" * 64,
        sdk_version="1.1.0",
        size_bytes=1024,
        manifest={"id": "test_game"},
        supported_languages=["en"],
        validation_report={"ok": True, "summary": {"blocker": 0}},
        e2e_report={"passed": False},
    )
    attach_snapshot(blocked_version, game)
    _mark_reviewed(blocked_version)

    result = publish_version(game, blocked_version)

    assert not result.ok
    assert result.reason == "V_AUTOTEST_FAILED"
    game.refresh_from_db()
    assert game.current_version_id is None


def test_autotest_gate_requires_complete_playwright_proof_when_configured() -> None:
    static = SimpleNamespace(e2e_report={"passed": True, "kind": "static", "playwright": False})
    # A bare positive flag is not enough: the full browser report is covered
    # by tests/integration/test_browser_publish_gate.py.
    bare = SimpleNamespace(e2e_report={"passed": True, "playwright": True})
    failed = SimpleNamespace(e2e_report={"passed": False, "playwright": True})

    with override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True):
        assert autotest_passed(static) is False
        assert autotest_passed(bare) is False
        assert autotest_passed(failed) is False
    with override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=False):
        assert autotest_passed(static) is True


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_publish_blocks_static_only_autotest_when_browser_required(
    pipeline_env: Path,
) -> None:
    first = _run(pipeline_env, _package())
    assert first.game is not None and first.version is not None
    assert first.version.e2e_report.get("playwright") is False

    result = publish_version(first.game, first.version)

    assert not result.ok
    assert result.reason == "V_AUTOTEST_FAILED"
    first.game.refresh_from_db()
    assert first.game.status != Game.STATUS_PUBLISHED
    assert first.game.current_version_id is None


@pytest.mark.parametrize(
    ("key", "code"),
    [
        ("admin", "V_HOST_RESERVED"),
        ("staff_portal", "V_HOST_RESERVED"),
        ("qa_preview", "V_HOST_RESERVED"),
        ("custom_game_", "V_ID_FORMAT"),
        ("valid_game", None),
    ],
)
@override_settings(CANDIDATE_PREVIEW_HOST="qa-preview.games.test")
def test_import_respects_reserved_hosts(pipeline_env, key, code):
    from apps.theme.models import SiteSettings

    SiteSettings.objects.create(reserved_host_labels=["Staff-Portal"])
    manifest = _manifest()
    manifest["id"] = key
    result = _run(
        pipeline_env,
        _package(extra={"manifest.json": json.dumps(manifest).encode()}),
        reviewed=False,
    )
    if code:
        assert not result.ok and code in {item.code for item in result.report.diagnostics}
        assert not Game.objects.filter(technical_id=key).exists()
    else:
        assert result.game.host_label == "valid-game"


def test_import_rechecks_reservation_under_lock(pipeline_env, monkeypatch):
    from apps.theme.models import SiteSettings

    lock = importer._lock_import

    def reserve_before_lock(key):
        SiteSettings.objects.create(reserved_host_labels=[key.replace("_", "-")])
        lock(key)

    monkeypatch.setattr(importer, "_lock_import", reserve_before_lock)
    result = _run(pipeline_env, _package(), reviewed=False)
    assert not result.ok and "V_HOST_RESERVED" in {item.code for item in result.report.diagnostics}
    assert not Game.objects.filter(technical_id=_manifest()["id"]).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "damage", ["missing", "replaced", "extra", "symlink", "host_symlink", "special"]
)
def test_rollback_requires_the_published_bundle(pipeline_env: Path, damage: str) -> None:
    from apps.crm.models import AdminAuditLog

    first = _run(pipeline_env, _package())
    game = first.game
    assert publish_version(game, first.version).ok
    second = _run(
        pipeline_env, _package(version="1.1.0", game_js="var second = true;"), target_game=game
    )
    assert publish_version(game, second.version).ok
    game.refresh_from_db()
    before = (game.current_version_id, game.leaderboard_epoch, game.status, game.updated_at)
    audits = AdminAuditLog.objects.count()
    folder = pipeline_env / "runtime" / game.host_label / first.version.runtime_hash
    entry = folder / "index.html"
    assert entry.is_file()
    if damage == "missing":
        folder.rename(pipeline_env / "absent")
    elif damage == "replaced":
        raw = entry.read_bytes()
        entry.write_bytes(b"!" + raw[1:])
    elif damage == "extra":
        (folder / "extra.js").write_bytes(b"unexpected")
    elif damage == "symlink":
        entry.rename(pipeline_env / "copy")
        entry.symlink_to(pipeline_env / "copy")
    elif damage == "host_symlink":
        folder.parent.rename(pipeline_env / "moved")
        folder.parent.symlink_to(pipeline_env / "moved", target_is_directory=True)
    else:
        os.mkfifo(folder / "pipe")
    result = rollback_version(game, first.version)
    assert not result.ok
    assert result.reason == "V_RUNTIME_UNAVAILABLE"
    game.refresh_from_db()
    assert (game.current_version_id, game.leaderboard_epoch, game.status, game.updated_at) == before
    assert AdminAuditLog.objects.count() == audits


@pytest.mark.django_db
def test_failed_runtime_rollback_reverts_epoch_decision(pipeline_env: Path) -> None:
    from apps.crm.models import AdminAuditLog

    first = _run(pipeline_env, _package())
    game = first.game
    assert publish_version(game, first.version).ok
    second = _version_for(game, "2.0.0", direction="lower_is_better")
    assert publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW).ok
    game.refresh_from_db()
    before = AdminAuditLog.objects.count()
    folder = pipeline_env / "runtime" / game.host_label / first.version.runtime_hash
    (folder / first.version.entry_path).unlink()
    result = rollback_version(game, first.version, epoch_decision=EPOCH_DECISION_NEW)
    assert not result.ok and result.reason == "V_RUNTIME_UNAVAILABLE"
    game.refresh_from_db()
    assert game.current_version_id == second.pk and game.leaderboard_epoch == 2
    assert game.score_direction == "lower_is_better"
    assert AdminAuditLog.objects.count() == before
