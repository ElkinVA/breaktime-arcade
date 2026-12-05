"""Dev-only game seed command guard and review fixture."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.accounts.models import User
from apps.catalog.models import Game, GameVersion, Genre
from apps.crm.models import AdminAuditLog
from apps.pipeline.services import dev_review
from apps.pipeline.services.dev_review import DEV_REVIEWER_LOGIN, ensure_dev_reviewer
from apps.pipeline.services.review import ManualReviewResult


@override_settings(DEBUG=False)
@pytest.mark.django_db
def test_seed_dev_game_refuses_outside_debug(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    path = tmp_path / "game.zip"
    path.write_bytes(b"zip")

    with pytest.raises(CommandError, match="dev-only"):
        call_command("seed_dev_game", str(path))

    assert not User.objects.filter(login=DEV_REVIEWER_LOGIN).exists()
    assert not Game.objects.exists()


def _seed_fixture(suffix: str = "seed") -> tuple[Game, GameVersion]:
    genre = Genre.objects.create(code=f"casual-{suffix}")
    game = Game.objects.create(
        technical_id=f"seed_{suffix}",
        host_label=f"seed-{suffix}.games.test",
        slug=f"seed-{suffix}",
        primary_genre=genre,
    )
    version = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="1" * 64,
        runtime_hash="2" * 64,
        sdk_version="1.1.0",
        size_bytes=1000,
        manifest={"score": {"direction": "higher_is_better", "schemaVersion": 1}},
        supported_languages=["en"],
        validation_report={"ok": True, "summary": {"blocker": 0}},
        e2e_report={"passed": True, "playwright": True},
    )
    from apps.catalog.models import GameVersionCatalog
    from apps.pipeline.services.snapshot import GAME_METADATA_FIELDS, _save_catalog_hash

    catalog = GameVersionCatalog.objects.create(
        version=version,
        primary_genre=genre,
        **{
            field: getattr(game, field)
            for field in GAME_METADATA_FIELDS
            if field != "primary_genre"
        },
    )
    _save_catalog_hash(catalog)
    return game, version


def _fake_import(game: Game, version: GameVersion) -> SimpleNamespace:
    return SimpleNamespace(
        status="imported",
        game=game,
        version=version,
        report=SimpleNamespace(diagnostics=[]),
    )


@override_settings(DEBUG=True)
@pytest.mark.django_db
def test_seed_dev_game_records_real_dev_review_and_publishes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    game, version = _seed_fixture("success")
    from apps.catalog.management.commands import seed_dev_game as command_module

    monkeypatch.setattr(
        command_module,
        "import_package",
        lambda *_args, **_kwargs: _fake_import(game, version),
    )
    path = tmp_path / "game.zip"
    path.write_bytes(b"zip")

    call_command("seed_dev_game", str(path), "--genre", "casual-success")

    game.refresh_from_db()
    version.refresh_from_db()
    reviewer = User.objects.get(login=DEV_REVIEWER_LOGIN)
    assert game.current_version_id == version.id
    assert game.status == Game.STATUS_PUBLISHED
    assert version.manual_review_by_id == reviewer.id
    assert version.manual_review_at is not None
    assert reviewer.is_staff is True
    assert reviewer.is_active is True
    assert reviewer.has_usable_password() is False
    assert reviewer.check_password("correct horse battery staple") is False
    assert AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_type="game",
        object_id=game.id,
        after_data__version_id=str(version.id),
        after_data__manual_review_by_id=str(reviewer.id),
    ).exists()
    assert AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_type="game",
        object_id=game.id,
    ).exists()


@override_settings(DEBUG=True)
@pytest.mark.django_db
def test_seed_dev_game_does_not_publish_when_review_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    game, version = _seed_fixture("review_failure")
    from apps.catalog.management.commands import seed_dev_game as command_module

    monkeypatch.setattr(
        command_module,
        "import_package",
        lambda *_args, **_kwargs: _fake_import(game, version),
    )
    monkeypatch.setattr(
        command_module,
        "record_dev_review",
        lambda _version: ManualReviewResult(
            ok=False, reason="V_MANUAL_REVIEW_STATE_INVALID", version=version
        ),
    )
    path = tmp_path / "game.zip"
    path.write_bytes(b"zip")

    with pytest.raises(CommandError, match="manual review rejected"):
        call_command("seed_dev_game", str(path), "--genre", "casual-review-failure")

    game.refresh_from_db()
    version.refresh_from_db()
    assert game.current_version_id is None
    assert version.manual_review_at is None
    assert not AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_PUBLISHED).exists()


@override_settings(DEBUG=False)
def test_dev_reviewer_helper_refuses_outside_debug() -> None:
    with pytest.raises(RuntimeError, match="DEBUG=True"):
        ensure_dev_reviewer()
    with pytest.raises(RuntimeError, match="DEBUG=True"):
        dev_review.record_dev_review(SimpleNamespace())  # type: ignore[arg-type]
