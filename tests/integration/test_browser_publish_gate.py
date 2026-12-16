"""Production browser publish gate: freshness, binding and CRM-path coverage."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone
from publish_fixtures import attach_snapshot
from publish_fixtures import mark_reviewed as _mark_reviewed

from apps.accounts.models import StaffRole, User
from apps.catalog.models import Game, GameVersion, Genre
from apps.pipeline.services.publishing import publish_version
from apps.pipeline.services.rollback import rollback_version

HASH = "a" * 64
OTHER_HASH = "b" * 64
PASSWORD = "correct horse battery staple"
_REPORT_NOW = datetime.now(UTC)


def _browser_report(
    runtime_hash: str = HASH,
    *,
    generated_at: datetime | None = None,
    browser_generated_at: datetime | None = None,
    passed: bool = True,
    checks: list[dict[str, object]] | None = None,
    kind: str = "browser",
    browser_kind: str = "browser",
    playwright: bool = True,
    static_passed: bool = True,
    browser_passed: bool = True,
    browser_hash: str | None = None,
    include_static: bool = True,
    errors: list[str] | None = None,
) -> dict[str, object]:
    """Build a report in the exact shape produced by the import pipeline."""
    top_level_timestamp = generated_at or datetime.now(UTC)
    browser_timestamp = browser_generated_at or top_level_timestamp
    timestamp = top_level_timestamp.isoformat()
    browser_checks = checks or [
        {"name": "portal_page", "passed": True},
        {"name": "sdk_handshake", "passed": True},
        {"name": "page_errors", "passed": True},
    ]
    browser = {
        "passed": browser_passed,
        "kind": browser_kind,
        "playwright": True,
        "generated_at": browser_timestamp.isoformat(),
        "runtime_hash": runtime_hash if browser_hash is None else browser_hash,
        "checks": browser_checks,
        "errors": errors or [],
    }
    report: dict[str, object] = {
        "passed": passed,
        "kind": kind,
        "playwright": playwright,
        "generated_at": timestamp,
        "runtime_hash": runtime_hash,
        "checks": [{"name": "entry", "passed": True}, *browser_checks],
        "browser": browser,
        "errors": errors or [],
    }
    if include_static:
        report["static"] = {
            "passed": static_passed,
            "kind": "static",
            "checks": [{"name": "entry", "passed": True}],
        }
    return report


def _static_only_report() -> dict[str, object]:
    return {
        "passed": True,
        "kind": "static",
        "playwright": False,
        "generated_at": datetime.now(UTC).isoformat(),
        "checks": [{"name": "entry", "passed": True}],
    }


@pytest.fixture
def browser_game(db) -> Game:
    suffix = uuid4().hex[:10]
    genre = Genre.objects.create(code=f"browser-{suffix}")
    return Game.objects.create(
        technical_id=f"browser_{suffix}",
        host_label=f"browser-{suffix}",
        slug=f"browser-{suffix}",
        primary_genre=genre,
    )


def _version(
    game: Game,
    semver: str,
    report: object,
    *,
    runtime_hash: str = HASH,
) -> GameVersion:
    version = GameVersion.objects.create(
        game=game,
        semver=semver,
        package_hash=uuid4().hex + uuid4().hex,
        runtime_hash=runtime_hash,
        sdk_version="1.1.0",
        size_bytes=1024,
        manifest={
            "id": game.technical_id,
            "score": {"direction": "higher_is_better", "schemaVersion": 1},
        },
        supported_languages=["en"],
        validation_report={"ok": True, "summary": {"blocker": 0}},
        e2e_report=report,
    )
    attach_snapshot(version, game)
    _mark_reviewed(version)
    return version


def _expected(game: Game, version: GameVersion) -> dict[str, str]:
    return {
        "version_id": str(version.id),
        "expected_target_version_id": str(version.id),
        "expected_current_version_id": (
            str(game.current_version_id) if game.current_version_id else ""
        ),
        "expected_leaderboard_epoch": str(game.leaderboard_epoch),
    }


def _crm_client() -> Client:
    staff = User.objects.create_user(
        login=f"browser-crm-{uuid4().hex[:8]}",
        password=PASSWORD,
        is_staff=True,
        crm_role=StaffRole.OWNER,
    )
    User.objects.filter(pk=staff.pk).update(totp_confirmed_at=timezone.now())
    client = Client()
    client.force_login(staff)
    session = client.session
    session["ba_2fa_verified"] = True
    session["crm_step_up_at"] = timezone.now().isoformat()
    session.save()
    return client


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_exact_current_candidate_browser_report_publishes(browser_game: Game) -> None:
    version = _version(browser_game, "1.0.0", _browser_report())

    result = publish_version(browser_game, version)

    assert result.ok, result.reason
    browser_game.refresh_from_db()
    assert browser_game.current_version_id == version.id
    assert browser_game.status == Game.STATUS_PUBLISHED


@pytest.mark.parametrize(
    ("case", "report"),
    [
        ("missing", {}),
        ("non-dict", []),
        ("bare-passed", {"passed": True, "playwright": True}),
        ("static-only", _static_only_report()),
        ("wrong-hash", _browser_report(OTHER_HASH)),
        ("browser-hash-mismatch", _browser_report(browser_hash=OTHER_HASH)),
        (
            "failed-check",
            _browser_report(
                checks=[
                    {"name": "portal_page", "passed": True},
                    {"name": "sdk_handshake", "passed": False},
                    {"name": "page_errors", "passed": True},
                ]
            ),
        ),
        (
            "missing-required-check",
            _browser_report(
                checks=[
                    {"name": "portal_page", "passed": True},
                    {"name": "page_errors", "passed": True},
                ]
            ),
        ),
        ("failed-browser", _browser_report(browser_passed=False)),
        ("failed-static", _browser_report(static_passed=False)),
        ("not-browser-kind", _browser_report(kind="static")),
        ("nested-not-browser-kind", _browser_report(browser_kind="static")),
        ("no-playwright", _browser_report(playwright=False)),
        ("missing-static", _browser_report(include_static=False)),
        ("page-errors", _browser_report(errors=["boom"])),
        (
            "nested-timestamp-mismatch",
            _browser_report(
                generated_at=_REPORT_NOW,
                browser_generated_at=_REPORT_NOW + timedelta(seconds=1),
            ),
        ),
        ("naive-timestamp", _browser_report(generated_at=datetime.now())),
        (
            "future-timestamp",
            _browser_report(generated_at=datetime.now(UTC) + timedelta(days=1)),
        ),
    ],
)
@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_invalid_browser_evidence_blocks_publication(
    browser_game: Game, case: str, report: object
) -> None:
    version = _version(browser_game, "1.0.0", report)

    result = publish_version(browser_game, version)

    assert not result.ok, case
    assert result.reason == "V_AUTOTEST_FAILED", case
    browser_game.refresh_from_db()
    assert browser_game.current_version_id is None


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_stale_browser_report_is_rejected(browser_game: Game) -> None:
    version = _version(
        browser_game,
        "1.0.0",
        _browser_report(generated_at=datetime.now(UTC) - timedelta(minutes=5)),
    )

    with override_settings(BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS=60):
        result = publish_version(browser_game, version)

    assert not result.ok
    assert result.reason == "V_AUTOTEST_FAILED"


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_zero_max_age_fails_closed(browser_game: Game) -> None:
    version = _version(browser_game, "1.0.0", _browser_report())

    with override_settings(BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS=0):
        result = publish_version(browser_game, version)

    assert not result.ok
    assert result.reason == "V_AUTOTEST_FAILED"


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_report_for_one_candidate_cannot_be_reused_for_an_update(browser_game: Game) -> None:
    first = _version(browser_game, "1.0.0", _browser_report())
    assert publish_version(browser_game, first).ok

    wrong = _version(browser_game, "1.1.0", _browser_report(HASH), runtime_hash=OTHER_HASH)
    blocked = publish_version(browser_game, wrong)
    assert not blocked.ok
    assert blocked.reason == "V_AUTOTEST_FAILED"
    browser_game.refresh_from_db()
    assert browser_game.current_version_id == first.id

    exact = _version(browser_game, "1.2.0", _browser_report(OTHER_HASH), runtime_hash=OTHER_HASH)
    accepted = publish_version(browser_game, exact)
    assert accepted.ok, accepted.reason
    browser_game.refresh_from_db()
    assert browser_game.current_version_id == exact.id


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_rollback_keeps_historical_static_evidence_usable(
    browser_game: Game, published_bundle
) -> None:
    first = _version(
        browser_game,
        "1.0.0",
        _static_only_report(),
        runtime_hash=published_bundle(browser_game.host_label),
    )
    with override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=False):
        assert publish_version(browser_game, first).ok

    second = _version(browser_game, "2.0.0", _browser_report())
    assert publish_version(browser_game, second).ok

    rolled_back = rollback_version(browser_game, first)

    assert rolled_back.ok, rolled_back.reason
    browser_game.refresh_from_db()
    assert browser_game.current_version_id == first.id


@pytest.mark.django_db
@override_settings(PUBLISH_REQUIRE_BROWSER_AUTOTEST=True)
def test_crm_publish_path_cannot_bypass_browser_gate(browser_game: Game) -> None:
    client = _crm_client()
    publish_url = reverse("crm:game_publish", args=[browser_game.id])
    blocked_version = _version(browser_game, "1.0.0", _static_only_report())

    response = client.post(publish_url, _expected(browser_game, blocked_version))

    assert response.status_code == 302
    browser_game.refresh_from_db()
    assert browser_game.current_version_id is None

    accepted_version = _version(browser_game, "1.1.0", _browser_report())
    response = client.post(publish_url, _expected(browser_game, accepted_version))

    assert response.status_code == 302
    browser_game.refresh_from_db()
    assert browser_game.current_version_id == accepted_version.id
