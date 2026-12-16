"""Publication gates: first-version review and record-epoch decisions."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connections, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from publish_fixtures import attach_snapshot

from apps.accounts.models import StaffRole, User
from apps.catalog.models import Game, GameVersion, Genre
from apps.crm.models import AdminAuditLog
from apps.crm.services.audit import record_audit
from apps.crm.services.games import load_game_card
from apps.gameplay.models import GameResult, GameSession, LeaderboardEntry
from apps.leaderboards.services.queries import get_leaderboard
from apps.pipeline.models import GameImportDraft
from apps.pipeline.services.publishing import (
    ALREADY_CURRENT,
    EPOCH_DECISION_CANCEL,
    EPOCH_DECISION_NEW,
    ExpectedPublishState,
    manual_review_complete,
    publish_version,
    schedule_publish,
)
from apps.pipeline.services.review import (
    MANUAL_REVIEW_CHECKLIST,
    MANUAL_REVIEW_KEYS,
    V_MANUAL_REVIEW_ALREADY_COMPLETE,
    V_MANUAL_REVIEW_EVIDENCE_INVALID,
    V_MANUAL_REVIEW_STATE_INVALID,
    inspect_manual_review,
    record_manual_review,
)
from apps.pipeline.services.rollback import rollback_version

PASSWORD = "correct horse battery staple"


def _reviewer(login: str = "gate-reviewer") -> User:
    return User.objects.create_user(login=login, password=PASSWORD, is_staff=True)


def _staff_client() -> tuple[User, Client]:
    staff = User.objects.create_user(
        login="gate-owner",
        password=PASSWORD,
        is_staff=True,
        crm_role=StaffRole.OWNER,
    )
    User.objects.filter(pk=staff.pk).update(
        totp_confirmed_at=timezone.now(),
        totp_secret="",
    )
    staff.refresh_from_db()
    client = Client()
    client.force_login(staff)
    session = client.session
    session["ba_2fa_verified"] = True
    session["crm_step_up_at"] = timezone.now().isoformat()
    session.save()
    return staff, client


def _checklist() -> dict[str, bool]:
    return {key: True for key, _label in MANUAL_REVIEW_CHECKLIST}


def _expected(game: Game, version: GameVersion) -> dict[str, str]:
    """Hidden expected-state token as rendered by the CRM forms."""
    return {
        "expected_target_version_id": str(version.id),
        "expected_current_version_id": (
            str(game.current_version_id) if game.current_version_id else ""
        ),
        "expected_leaderboard_epoch": str(game.leaderboard_epoch),
    }


def _game(technical_id: str = "gate_game") -> Game:
    genre, _ = Genre.objects.get_or_create(code="gate_genre")
    return Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=f"slug-{technical_id}",
        primary_genre=genre,
    )


def _version(
    game: Game,
    semver: str,
    *,
    direction: str = "higher_is_better",
    schema_version: object = 1,
    reviewed: bool = False,
    autotest: bool = True,
    blockers: int = 0,
    manual_review_by: User | None = None,
    manual_review_at: datetime | None = None,
    runtime_hash: str | None = None,
) -> GameVersion:
    version = GameVersion.objects.create(
        game=game,
        semver=semver,
        package_hash=(semver * 10)[:64].ljust(64, "0"),
        runtime_hash=runtime_hash or (semver * 10)[:64].ljust(64, "0"),
        sdk_version="1.1.0",
        size_bytes=1000,
        manifest={
            "id": game.technical_id,
            "score": {"direction": direction, "schemaVersion": schema_version},
        },
        supported_languages=["en"],
        validation_report={"ok": blockers == 0, "summary": {"blocker": blockers}},
        e2e_report={"passed": autotest},
        manual_review_by=manual_review_by,
        manual_review_at=manual_review_at,
    )
    attach_snapshot(version, game)
    if reviewed:
        result = record_manual_review(version, reviewer=_reviewer(), checklist=_checklist())
        assert result.ok
        version.refresh_from_db()
    return version


def _entry(game: Game, version: GameVersion, user: User, value: int) -> LeaderboardEntry:
    now = timezone.now()
    session = GameSession.objects.create(
        game=game,
        game_version=version,
        subject_type=GameSession.SUBJECT_USER,
        subject_id=user.id,
        mode=GameSession.MODE_USER,
        state=GameSession.STATE_FINISHED,
        seed=f"gate-seed-{value}",
        max_session_seconds=1800,
        activated_at=now - timedelta(seconds=30),
        last_heartbeat_at=now,
        finished_at=now,
    )
    result = GameResult.objects.create(
        session=session,
        game=game,
        game_version=version,
        subject_type=GameResult.SUBJECT_USER,
        user=user,
        epoch=game.leaderboard_epoch,
        value=value,
        unit=game.score_unit,
        duration_ms=30_000,
        idempotency_key=f"gate-key-{value}",
    )
    return LeaderboardEntry.objects.create(
        game=game,
        epoch=game.leaderboard_epoch,
        user=user,
        best_result=result,
        value=value,
        achieved_at=result.created_at,
        trust_level=GameResult.TRUST_CLIENT_REPORTED,
    )


@pytest.mark.django_db
def test_first_version_requires_review_and_force_cannot_bypass() -> None:
    game = _game()
    version = _version(game, "1.0.0")
    reviewer = _reviewer()

    blocked = publish_version(game, version)
    forced = publish_version(game, version, force=True)

    assert not blocked.ok
    assert blocked.reason == "V_MANUAL_REVIEW_REQUIRED"
    assert not forced.ok
    assert forced.reason == "V_MANUAL_REVIEW_REQUIRED"
    game.refresh_from_db()
    assert game.current_version_id is None

    reviewed = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert reviewed.ok
    assert reviewed.version is not None
    assert reviewed.version.manual_review_by_id == reviewer.id
    assert reviewed.version.manual_review_at is not None
    published = publish_version(game, version)
    assert published.ok


@pytest.mark.django_db
def test_review_is_one_time_and_cannot_be_retargeted_or_rewritten() -> None:
    game = _game()
    version = _version(game, "1.0.0")
    first = _reviewer()
    second = _reviewer("gate-reviewer-2")

    assert record_manual_review(version, reviewer=first, checklist=_checklist()).ok
    repeated = record_manual_review(version, reviewer=second, checklist=_checklist())
    assert not repeated.ok
    assert repeated.reason == "V_MANUAL_REVIEW_ALREADY_COMPLETE"

    version.refresh_from_db()
    version.manual_review_by = second
    with pytest.raises(ValidationError):
        version.save(update_fields=["manual_review_by"])

    with pytest.raises(DatabaseError), transaction.atomic():
        GameVersion.objects.filter(pk=version.pk).update(manual_review_by=second)
    with pytest.raises(DatabaseError), transaction.atomic():
        GameVersion.objects.filter(pk=version.pk).update(manual_review_at=timezone.now())


@pytest.mark.django_db
def test_update_of_already_published_game_does_not_require_first_review() -> None:
    game = _game()
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "1.1.0", reviewed=False)

    result = publish_version(game, second)

    assert result.ok
    game.refresh_from_db()
    assert game.current_version_id == second.id


@pytest.mark.django_db
def test_score_direction_change_requires_decision_and_cancel_changes_nothing() -> None:
    game = _game()
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")

    required = publish_version(game, second)
    invalid = publish_version(game, second, epoch_decision="other")
    forced = publish_version(game, second, force=True)
    cancelled = publish_version(game, second, epoch_decision=EPOCH_DECISION_CANCEL)

    assert required.reason == "V_EPOCH_DECISION_REQUIRED"
    assert invalid.reason == "V_EPOCH_DECISION_INVALID"
    assert forced.reason == "V_EPOCH_DECISION_REQUIRED"
    assert cancelled.reason == "V_EPOCH_DECISION_CANCELLED"
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 1
    audit_count = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION
    ).count()
    assert audit_count == 1


@pytest.mark.django_db
def test_score_schema_change_new_epoch_preserves_old_rows_and_is_idempotent() -> None:
    game = _game()
    user = User.objects.create_user(login="gate-player", password=PASSWORD)
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    old_entry = _entry(game, first, user, 10)
    second = _version(game, "2.0.0", schema_version=2)

    published = publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW)

    assert published.ok
    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert game.leaderboard_epoch == 2
    assert game.score_schema_version == 2
    old_entry.refresh_from_db()
    assert old_entry.epoch == 1
    assert LeaderboardEntry.objects.filter(game=game, epoch=1).exists()
    assert not LeaderboardEntry.objects.filter(game=game, epoch=2).exists()
    current_board = get_leaderboard(game, limit=10, user=user)
    assert current_board["epoch"] == 2
    assert current_board["entries"] == []
    decision = AdminAuditLog.objects.get(action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION)
    assert decision.before_data["leaderboard_epoch"] == 1
    assert decision.after_data["leaderboard_epoch"] == 2
    assert decision.after_data["decision"] == EPOCH_DECISION_NEW

    repeated = publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW)
    assert repeated.ok
    game.refresh_from_db()
    assert game.leaderboard_epoch == 2


@pytest.mark.django_db(transaction=True)
def test_concurrent_new_epoch_is_applied_once() -> None:
    game = _game("concurrent_epoch")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")
    barrier = Barrier(2)

    def worker() -> bool:
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            return publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW).ok
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    assert results == [True, True]
    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert game.leaderboard_epoch == 2


@pytest.mark.django_db
def test_rollback_with_changed_rules_requires_the_same_decision(published_bundle) -> None:
    game = _game()
    first = _version(game, "1.0.0", reviewed=True, runtime_hash=published_bundle(game.host_label))
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")
    assert publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW).ok
    game.refresh_from_db()
    assert game.leaderboard_epoch == 2

    required = rollback_version(game, first)
    assert not required.ok
    assert required.reason == "V_EPOCH_DECISION_REQUIRED"
    cancelled = rollback_version(game, first, epoch_decision=EPOCH_DECISION_CANCEL)
    assert cancelled.reason == "V_EPOCH_DECISION_CANCELLED"
    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert game.leaderboard_epoch == 2
    assert game.score_direction == "lower_is_better"

    rolled_back = rollback_version(game, first, epoch_decision=EPOCH_DECISION_NEW)
    assert rolled_back.ok
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 3
    assert game.score_direction == "higher_is_better"


@pytest.mark.django_db
def test_schedule_fails_closed_for_review_and_epoch_gates() -> None:
    game = _game()
    first = _version(game, "1.0.0")
    scheduled = schedule_publish(game, first, timezone.now())
    assert scheduled.reason == "V_MANUAL_REVIEW_REQUIRED"

    reviewed = record_manual_review(first, reviewer=_reviewer(), checklist=_checklist())
    assert reviewed.ok
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")
    scheduled = schedule_publish(game, second, timezone.now())
    assert scheduled.reason == "V_EPOCH_DECISION_REQUIRED"


@pytest.mark.django_db
def test_crm_wizard_publish_path_blocks_unreviewed_first_version() -> None:
    game = _game("wizard_direct_gate")
    version = _version(game, "1.0.0")
    _reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="c" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=version,
    )
    url = reverse("crm:wizard_publish", args=[draft.id])

    response = client.post(
        url,
        {"version_id": str(version.id), **_expected(game, version)},
    )

    assert response.status_code == 200
    assert 'data-testid="crm-wizard-publish-error"' in response.content.decode()
    game.refresh_from_db()
    assert game.current_version_id is None


@pytest.mark.django_db
def test_crm_direct_publish_path_blocks_unreviewed_first_version() -> None:
    game = _game("direct_gate")
    version = _version(game, "1.0.0")
    reviewer, client = _staff_client()
    url = reverse("crm:game_publish", args=[game.id])

    response = client.post(
        url,
        {"version_id": str(version.id), **_expected(game, version)},
    )

    assert response.status_code == 302
    game.refresh_from_db()
    assert game.current_version_id is None

    result = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert result.ok
    response = client.post(
        url,
        {"version_id": str(version.id), **_expected(game, version)},
    )
    assert response.status_code == 302
    game.refresh_from_db()
    assert game.current_version_id == version.id


@pytest.mark.django_db
def test_crm_direct_publish_path_carries_explicit_epoch_decision() -> None:
    game = _game("direct_epoch")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")
    _reviewer, client = _staff_client()
    url = reverse("crm:game_publish", args=[game.id])

    blocked = client.post(
        url,
        {"version_id": str(second.id), **_expected(game, second)},
    )
    assert blocked.status_code == 302
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 1

    published = client.post(
        url,
        {
            "version_id": str(second.id),
            "epoch_decision": EPOCH_DECISION_NEW,
            **_expected(game, second),
        },
    )
    assert published.status_code == 302
    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert game.leaderboard_epoch == 2


@pytest.mark.django_db
def test_crm_manual_review_uses_authenticated_staff_and_ignores_client_identity() -> None:
    game = _game("wizard_gate")
    version = _version(game, "1.0.0")
    reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="a" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=version,
    )
    url = reverse("crm:wizard_manual_review", args=[draft.id])
    payload = {
        **{key: "on" for key, _label in MANUAL_REVIEW_CHECKLIST},
        "reviewer_id": "00000000-0000-0000-0000-000000000001",
        "manual_review_at": "2000-01-01T00:00:00+00:00",
    }

    response = client.post(url, payload)

    assert response.status_code == 302
    version.refresh_from_db()
    draft.refresh_from_db()
    assert version.manual_review_by_id == reviewer.id
    assert version.manual_review_at is not None
    assert version.manual_review_at.year != 2000
    assert draft.decisions["manual_review"]["reviewer_id"] == str(reviewer.id)


@pytest.mark.django_db
def test_crm_manual_review_requires_step_up_and_full_checklist() -> None:
    game = _game("wizard_gate_2")
    version = _version(game, "1.0.0")
    _reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="b" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=version,
    )
    url = reverse("crm:wizard_manual_review", args=[draft.id])

    incomplete = client.post(url, {"visual": "on"})
    assert incomplete.status_code == 302
    version.refresh_from_db()
    assert version.manual_review_at is None

    session = client.session
    session.pop("crm_step_up_at", None)
    session.save()
    response = client.post(url, {key: "on" for key, _label in MANUAL_REVIEW_CHECKLIST})
    assert response.status_code == 302
    assert response.url.startswith(reverse("crm:step_up"))


@pytest.mark.django_db
def test_epoch_decision_without_score_change_is_invalid_for_publish() -> None:
    game = _game("nochange_publish")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0")
    epoch_audits = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION
    ).count()

    for decision in (EPOCH_DECISION_CANCEL, EPOCH_DECISION_NEW, "other"):
        result = publish_version(game, second, epoch_decision=decision)
        assert not result.ok
        assert result.reason == "V_EPOCH_DECISION_INVALID"

    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 1
    assert game.score_direction == "higher_is_better"
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION).count()
        == epoch_audits
    )
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        after_data__current_version_id=str(second.id),
    ).exists()


@pytest.mark.django_db
def test_epoch_decision_without_score_change_is_invalid_for_rollback() -> None:
    game = _game("nochange_rollback")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0")
    assert publish_version(game, second).ok

    for decision in (EPOCH_DECISION_CANCEL, EPOCH_DECISION_NEW):
        result = rollback_version(game, first, epoch_decision=decision)
        assert not result.ok
        assert result.reason == "V_EPOCH_DECISION_INVALID"

    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert game.leaderboard_epoch == 1
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION
    ).exists()


@pytest.mark.django_db
def test_repeat_publish_is_an_idempotent_noop() -> None:
    game = _game("idempotent_publish")
    version = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, version).ok
    published_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED
    ).count()

    repeated = publish_version(game, version)
    repeated_with_decision = publish_version(game, version, epoch_decision=EPOCH_DECISION_NEW)

    assert repeated.ok and repeated.reason == ALREADY_CURRENT
    assert repeated_with_decision.ok and repeated_with_decision.reason == ALREADY_CURRENT
    game.refresh_from_db()
    assert game.current_version_id == version.id
    assert game.leaderboard_epoch == 1
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_PUBLISHED).count()
        == published_before
    )
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION
    ).exists()


@pytest.mark.django_db
def test_repeat_rollback_is_an_idempotent_noop(published_bundle) -> None:
    game = _game("idempotent_rollback")
    first = _version(game, "1.0.0", reviewed=True, runtime_hash=published_bundle(game.host_label))
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0")
    assert publish_version(game, second).ok
    assert rollback_version(game, first).ok
    rolled_back_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_ROLLED_BACK
    ).count()

    repeated = rollback_version(game, first)

    assert repeated.ok and repeated.reason == ALREADY_CURRENT
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 1
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_ROLLED_BACK).count()
        == rolled_back_before
    )


@pytest.mark.django_db(transaction=True)
def test_concurrent_repeat_publish_records_one_publication_and_one_epoch() -> None:
    game = _game("concurrent_repeat")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")
    barrier = Barrier(2)

    def worker() -> bool:
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            return publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW).ok
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    assert results == [True, True]
    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert game.leaderboard_epoch == 2
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_PUBLISHED,
            after_data__current_version_id=str(second.id),
        ).count()
        == 1
    )
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION).count() == 1
    )


@pytest.mark.django_db
def test_stale_publish_state_is_rejected_without_changes() -> None:
    game = _game("stale_publish")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    replacement = _version(game, "2.0.0", direction="lower_is_better")
    candidate = _version(game, "3.0.0", schema_version=2)
    snapshot = ExpectedPublishState(
        current_version_id=str(first.id),
        leaderboard_epoch=1,
        target_version_id=str(candidate.id),
    )
    assert publish_version(game, replacement, epoch_decision=EPOCH_DECISION_NEW).ok
    published_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED
    ).count()
    epoch_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION
    ).count()

    stale = publish_version(
        game,
        candidate,
        epoch_decision=EPOCH_DECISION_NEW,
        expected_state=snapshot,
    )

    assert not stale.ok
    assert stale.reason == "V_PUBLISH_STATE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == replacement.id
    assert game.leaderboard_epoch == 2
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_PUBLISHED).count()
        == published_before
    )
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION).count()
        == epoch_before
    )


@pytest.mark.django_db
def test_stale_rollback_state_is_rejected_without_changes() -> None:
    game = _game("stale_rollback")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    second = _version(game, "2.0.0", direction="lower_is_better")
    assert publish_version(game, second, epoch_decision=EPOCH_DECISION_NEW).ok
    snapshot = ExpectedPublishState(
        current_version_id=str(second.id),
        leaderboard_epoch=2,
        target_version_id=str(first.id),
    )
    third = _version(game, "3.0.0", direction="higher_is_better")
    assert publish_version(game, third, epoch_decision=EPOCH_DECISION_NEW).ok
    rolled_back_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_ROLLED_BACK
    ).count()

    stale = rollback_version(game, first, expected_state=snapshot)

    assert not stale.ok
    assert stale.reason == "V_PUBLISH_STATE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == third.id
    assert game.leaderboard_epoch == 3
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_ROLLED_BACK).count()
        == rolled_back_before
    )


@pytest.mark.django_db
def test_crm_direct_publish_rejects_missing_and_stale_state() -> None:
    game = _game("crm_stale_direct")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    replacement = _version(game, "2.0.0", direction="lower_is_better")
    candidate = _version(game, "3.0.0", direction="lower_is_better")
    _reviewer, client = _staff_client()
    url = reverse("crm:game_publish", args=[game.id])

    missing = client.post(url, {"version_id": str(candidate.id)}, follow=True)
    assert "Состояние игры изменилось" in missing.content.decode()
    game.refresh_from_db()
    assert game.current_version_id == first.id

    stale_payload = {
        "version_id": str(candidate.id),
        "expected_target_version_id": str(candidate.id),
        "expected_current_version_id": str(first.id),
        "expected_leaderboard_epoch": "1",
        "epoch_decision": EPOCH_DECISION_NEW,
    }
    assert publish_version(game, replacement, epoch_decision=EPOCH_DECISION_NEW).ok
    stale = client.post(url, stale_payload, follow=True)
    assert "Состояние игры изменилось" in stale.content.decode()
    game.refresh_from_db()
    assert game.current_version_id == replacement.id
    assert game.leaderboard_epoch == 2

    fresh = client.post(
        url,
        {
            "version_id": str(candidate.id),
            **_expected(game, candidate),
        },
    )
    assert fresh.status_code == 302
    game.refresh_from_db()
    assert game.current_version_id == candidate.id

    rollback_missing = client.post(
        reverse("crm:game_rollback", args=[game.id]),
        {"version_id": str(first.id)},
        follow=True,
    )
    assert "Состояние игры изменилось" in rollback_missing.content.decode()
    game.refresh_from_db()
    assert game.current_version_id == candidate.id


@pytest.mark.django_db
def test_crm_wizard_stale_state_shows_clear_error_and_fresh_form_works() -> None:
    game = _game("crm_stale_wizard")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0")
    replacement = _version(game, "3.0.0")
    _reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="d" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=candidate,
    )
    url = reverse("crm:wizard_publish", args=[draft.id])

    page = client.get(url)
    content = page.content.decode()
    assert 'name="expected_current_version_id"' in content
    assert 'name="expected_target_version_id"' in content
    assert f'value="{first.id}"' in content
    assert f'value="{candidate.id}"' in content

    assert publish_version(game, replacement).ok
    stale = client.post(
        url,
        {
            "version_id": str(candidate.id),
            "expected_target_version_id": str(candidate.id),
            "expected_current_version_id": str(first.id),
            "expected_leaderboard_epoch": "1",
        },
    )
    assert stale.status_code == 200
    body = stale.content.decode()
    assert 'data-testid="crm-wizard-publish-error"' in body
    assert "Состояние игры изменилось" in body
    game.refresh_from_db()
    draft.refresh_from_db()
    assert game.current_version_id == replacement.id
    assert draft.status == GameImportDraft.STATUS_IMPORTED

    refreshed = client.get(url).content.decode()
    assert f'value="{replacement.id}"' in refreshed
    published = client.post(
        url,
        {
            "version_id": str(candidate.id),
            **_expected(game, candidate),
        },
    )
    assert published.status_code == 302
    game.refresh_from_db()
    draft.refresh_from_db()
    assert game.current_version_id == candidate.id
    assert draft.status == GameImportDraft.STATUS_PUBLISHED


@pytest.mark.django_db
def test_wizard_rejects_epoch_decision_without_score_change_without_saving_it() -> None:
    game = _game("wizard_nochange_decision")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0")
    _reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="e" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=candidate,
    )
    decisions_before = dict(draft.decisions)

    response = client.post(
        reverse("crm:wizard_publish", args=[draft.id]),
        {
            "version_id": str(candidate.id),
            "epoch_decision": EPOCH_DECISION_CANCEL,
            **_expected(game, candidate),
        },
    )

    assert response.status_code == 200
    assert "Недопустимое решение" in response.content.decode()
    game.refresh_from_db()
    draft.refresh_from_db()
    assert game.current_version_id == first.id
    assert draft.status == GameImportDraft.STATUS_IMPORTED
    assert draft.decisions == decisions_before
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION
    ).exists()


@pytest.mark.django_db
def test_wizard_and_card_explain_pending_epoch_decision() -> None:
    game = _game("epoch_ui")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0", schema_version=2)
    _reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="f" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=candidate,
    )

    check = client.get(reverse("crm:wizard_check", args=[draft.id]))
    check_body = check.content.decode()
    assert "Автоматические проверки пройдены." in check_body
    assert "требуется решение владельца об эпохе рекордов" in check_body
    assert 'data-testid="crm-wizard-next-publish"' in check_body
    assert 'data-testid="crm-wizard-epoch-required"' in check_body

    publish = client.get(reverse("crm:wizard_publish", args=[draft.id]))
    publish_body = publish.content.decode()
    assert "решение об эпохе рекордов ещё требуется" in publish_body
    assert 'value="new_epoch"' in publish_body
    assert 'value="cancel"' in publish_body
    assert publish_body.count("<option") == 3  # placeholder + the two decisions
    assert 'name="expected_current_version_id"' in publish_body
    assert f'value="{first.id}"' in publish_body
    assert 'name="expected_leaderboard_epoch"' in publish_body
    assert 'name="expected_target_version_id"' in publish_body
    assert f'value="{candidate.id}"' in publish_body

    card = client.get(reverse("crm:game_detail", args=[game.id]))
    card_body = card.content.decode()
    assert 'data-testid="crm-publish-epoch-decision"' in card_body
    assert 'data-testid="crm-rollback-epoch-decision"' in card_body
    assert 'name="expected_leaderboard_epoch"' in card_body
    assert 'name="expected_target_version_id"' in card_body


@pytest.mark.django_db
def test_wizard_and_direct_publish_both_require_epoch_decision() -> None:
    game = _game("require_decision_both")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0", schema_version=2)
    _reviewer, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="9" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=candidate,
    )

    wizard = client.post(
        reverse("crm:wizard_publish", args=[draft.id]),
        {"version_id": str(candidate.id), **_expected(game, candidate)},
    )
    assert wizard.status_code == 200
    assert "Правила счёта изменились" in wizard.content.decode()
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 1

    direct = client.post(
        reverse("crm:game_publish", args=[game.id]),
        {"version_id": str(candidate.id), **_expected(game, candidate)},
        follow=True,
    )
    assert "Правила счёта изменились" in direct.content.decode()
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert game.leaderboard_epoch == 1


@pytest.mark.django_db
def test_crm_repeat_publish_reports_already_current() -> None:
    game = _game("crm_idempotent")
    version = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, version).ok
    published_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED
    ).count()
    _reviewer, client = _staff_client()

    response = client.post(
        reverse("crm:game_publish", args=[game.id]),
        {"version_id": str(version.id), **_expected(game, version)},
        follow=True,
    )

    assert "уже является текущей" in response.content.decode()
    assert (
        AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_GAME_PUBLISHED).count()
        == published_before
    )


@pytest.mark.django_db
def test_manual_review_evidence_survives_reviewer_deletion_and_ui() -> None:
    game = _game("review_deleted")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("deleted-reviewer")
    reviewer_id = reviewer.id
    reviewer_login = reviewer.login
    reviewed = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert reviewed.ok

    event = AdminAuditLog.objects.get(
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_type="game",
        object_id=game.id,
        after_data__version_id=str(version.id),
    )
    assert event.before_data == {"manual_review_by_id": None, "manual_review_at": None}
    assert event.after_data["manual_review_by_id"] == str(reviewer_id)
    assert event.after_data["manual_review_by_login"] == reviewer_login
    assert event.after_data["checklist"] == dict.fromkeys(MANUAL_REVIEW_KEYS, True)

    reviewer.delete()
    version.refresh_from_db()
    assert version.manual_review_by_id is None
    assert version.manual_review_at is not None
    inspection = inspect_manual_review(version)
    assert inspection.evidence is not None
    assert inspection.evidence.reviewer_id == reviewer_id
    assert inspection.evidence.reviewer_label == reviewer_login
    assert manual_review_complete(version)

    replacement = _reviewer("replacement-reviewer")
    repeated = record_manual_review(version, reviewer=replacement, checklist=_checklist())
    assert not repeated.ok
    assert repeated.reason == V_MANUAL_REVIEW_ALREADY_COMPLETE
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
            object_id=game.id,
        ).count()
        == 1
    )

    published = publish_version(game, version)
    assert published.ok
    card = load_game_card(game.id, ("en",))
    assert card is not None
    row = next(item for item in card.versions if item.version.id == version.id)
    assert row.manual_review is not None
    assert row.manual_review.reviewer_label == reviewer_login
    assert row.manual_review_complete


@pytest.mark.django_db
def test_deactivated_reviewer_evidence_remains_valid() -> None:
    game = _game("review_deactivated")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("deactivated-reviewer")
    assert record_manual_review(version, reviewer=reviewer, checklist=_checklist()).ok
    reviewer.is_active = False
    reviewer.save(update_fields=["is_active"])
    version.refresh_from_db()

    assert manual_review_complete(version)
    assert publish_version(game, version).ok


@pytest.mark.django_db
def test_direct_review_fields_without_audit_fail_closed() -> None:
    game = _game("fields_without_audit")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("fields-reviewer")
    GameVersion.objects.filter(pk=version.pk).update(
        manual_review_by=reviewer,
        manual_review_at=timezone.now(),
    )
    version.refresh_from_db()

    inspection = inspect_manual_review(version)
    assert inspection.evidence is None
    assert inspection.invalid
    assert not manual_review_complete(version)
    blocked = publish_version(game, version)
    assert not blocked.ok
    assert blocked.reason == V_MANUAL_REVIEW_EVIDENCE_INVALID
    repeated = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert not repeated.ok
    assert repeated.reason == V_MANUAL_REVIEW_STATE_INVALID
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_id=game.id,
    ).exists()


@pytest.mark.parametrize("mode", ["reviewer_only", "timestamp_only"])
@pytest.mark.django_db
def test_inconsistent_legacy_review_fields_fail_closed(mode: str) -> None:
    game = _game(f"legacy_review_{mode}")
    reviewer = _reviewer(f"legacy-{mode}")
    if mode == "reviewer_only":
        version = _version(game, "1.0.0", manual_review_by=reviewer)
    else:
        version = _version(game, "1.0.0", manual_review_at=timezone.now())

    inspection = inspect_manual_review(version)
    assert inspection.evidence is None
    assert inspection.invalid
    assert not manual_review_complete(version)
    blocked = publish_version(game, version)
    assert not blocked.ok
    assert blocked.reason == V_MANUAL_REVIEW_EVIDENCE_INVALID
    repeated = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert not repeated.ok
    assert repeated.reason == V_MANUAL_REVIEW_STATE_INVALID
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_id=game.id,
    ).exists()


@pytest.mark.django_db
def test_forged_review_audit_is_rejected() -> None:
    game = _game("forged_review")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("forged-reviewer")
    timestamp = timezone.now()
    GameVersion.objects.filter(pk=version.pk).update(
        manual_review_by=reviewer,
        manual_review_at=timestamp,
    )
    version.refresh_from_db()
    record_audit(
        actor=reviewer,
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_type="game",
        object_id=game.id,
        before={"manual_review_by_id": None, "manual_review_at": None},
        after={
            "version_id": str(version.id),
            "manual_review_by_id": str(reviewer.id),
            "manual_review_at": timestamp.isoformat(),
            "checklist": {"visual": True},
        },
    )

    inspection = inspect_manual_review(version)
    assert inspection.evidence is None
    assert inspection.has_events
    assert inspection.invalid
    blocked = publish_version(game, version)
    assert not blocked.ok
    assert blocked.reason == V_MANUAL_REVIEW_EVIDENCE_INVALID
    repeated = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert not repeated.ok
    assert repeated.reason == V_MANUAL_REVIEW_STATE_INVALID


@pytest.mark.django_db
def test_duplicate_review_audit_events_fail_closed() -> None:
    game = _game("duplicate_review")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("duplicate-reviewer")
    assert record_manual_review(version, reviewer=reviewer, checklist=_checklist()).ok
    event = AdminAuditLog.objects.get(
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_type="game",
        object_id=game.id,
        after_data__version_id=str(version.id),
    )
    record_audit(
        actor=reviewer,
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_type="game",
        object_id=game.id,
        before=event.before_data,
        after=event.after_data,
    )
    version.refresh_from_db()

    inspection = inspect_manual_review(version)
    assert inspection.evidence is None
    assert inspection.has_events
    assert inspection.invalid
    blocked = publish_version(game, version)
    assert not blocked.ok
    assert blocked.reason == V_MANUAL_REVIEW_EVIDENCE_INVALID
    repeated = record_manual_review(version, reviewer=reviewer, checklist=_checklist())
    assert not repeated.ok
    assert repeated.reason == V_MANUAL_REVIEW_STATE_INVALID
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
            object_id=game.id,
        ).count()
        == 2
    )


@pytest.mark.django_db(transaction=True)
def test_concurrent_review_attempts_create_one_audit() -> None:
    game = _game("concurrent_double_review")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("double-reviewer")
    barrier = Barrier(2)

    def worker() -> object:
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            return record_manual_review(version, reviewer=reviewer, checklist=_checklist())
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _index: worker(), range(2)))

    assert sum(1 for result in results if result.ok) == 1
    assert all(result.ok or result.reason == V_MANUAL_REVIEW_ALREADY_COMPLETE for result in results)
    version.refresh_from_db()
    assert inspect_manual_review(version).evidence is not None
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
            object_id=game.id,
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_review_audit_failure_rolls_back_version_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    game = _game("review_audit_failure")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("rollback-reviewer")

    def fail_audit(**_kwargs: object) -> None:
        raise RuntimeError("audit write failed")

    monkeypatch.setattr("apps.crm.services.audit.record_audit", fail_audit)
    with pytest.raises(RuntimeError, match="audit write failed"):
        record_manual_review(version, reviewer=reviewer, checklist=_checklist())

    version.refresh_from_db()
    assert version.manual_review_by_id is None
    assert version.manual_review_at is None
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
        object_id=game.id,
    ).exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_review_and_first_publish_serialize() -> None:
    game = _game("concurrent_review")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("concurrent-reviewer")
    barrier = Barrier(2)

    def review_worker() -> object:
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            return record_manual_review(version, reviewer=reviewer, checklist=_checklist())
        finally:
            connections.close_all()

    def publish_worker() -> object:
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            return publish_version(game, version)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        review_result, publish_result = list(
            pool.map(lambda worker: worker(), (review_worker, publish_worker))
        )

    assert review_result.ok
    if not publish_result.ok:
        assert publish_result.reason == "V_MANUAL_REVIEW_REQUIRED"
        publish_result = publish_version(game, version)
    assert publish_result.ok
    game.refresh_from_db()
    version.refresh_from_db()
    assert game.current_version_id == version.id
    assert manual_review_complete(version)
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
            object_id=game.id,
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_crm_direct_publish_rejects_fields_without_audit() -> None:
    game = _game("crm_fields_without_audit")
    version = _version(game, "1.0.0")
    reviewer = _reviewer("crm-fields-reviewer")
    GameVersion.objects.filter(pk=version.pk).update(
        manual_review_by=reviewer,
        manual_review_at=timezone.now(),
    )
    version.refresh_from_db()
    _reviewer_obj, client = _staff_client()

    response = client.post(
        reverse("crm:game_publish", args=[game.id]),
        {"version_id": str(version.id), **_expected(game, version)},
        follow=True,
    )

    assert "Историческое подтверждение ручной проверки" in response.content.decode()
    game.refresh_from_db()
    assert game.current_version_id is None
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_id=game.id,
    ).exists()


@pytest.mark.django_db
def test_wizard_rejects_foreign_version_of_same_game() -> None:
    game = _game("wizard_foreign_version")
    draft_version = _version(game, "1.0.0")
    foreign = _version(game, "2.0.0", reviewed=True)
    _staff, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="f" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=draft_version,
    )

    response = client.post(
        reverse("crm:wizard_publish", args=[draft.id]),
        {"version_id": str(foreign.id), **_expected(game, foreign)},
    )

    assert response.status_code == 200
    assert 'data-testid="crm-wizard-publish-error"' in response.content.decode()
    game.refresh_from_db()
    draft.refresh_from_db()
    assert game.current_version_id is None
    assert draft.status == GameImportDraft.STATUS_IMPORTED
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_id=game.id,
    ).exists()


@pytest.mark.django_db
def test_wizard_publishes_draft_version_when_version_id_is_omitted() -> None:
    game = _game("wizard_implicit_version")
    version = _version(game, "1.0.0", reviewed=True)
    _staff, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="1" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=version,
    )

    response = client.post(
        reverse("crm:wizard_publish", args=[draft.id]),
        _expected(game, version),
    )

    assert response.status_code == 302
    game.refresh_from_db()
    draft.refresh_from_db()
    assert game.current_version_id == version.id
    assert draft.status == GameImportDraft.STATUS_PUBLISHED


@pytest.mark.django_db
def test_wizard_already_current_marks_only_its_draft_published() -> None:
    game = _game("wizard_already_current")
    version = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, version).ok
    _staff, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="2" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=version,
    )
    published_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_id=game.id,
    ).count()

    response = client.post(
        reverse("crm:wizard_publish", args=[draft.id]),
        {"version_id": str(version.id), **_expected(game, version)},
    )

    assert response.status_code == 302
    draft.refresh_from_db()
    assert draft.status == GameImportDraft.STATUS_PUBLISHED
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_PUBLISHED,
            object_id=game.id,
        ).count()
        == published_before
    )


@pytest.mark.django_db
def test_expected_target_missing_or_mismatched_is_stale_for_publish() -> None:
    game = _game("expected_target_publish")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0")
    other = _version(game, "3.0.0")
    published_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_id=game.id,
    ).count()

    missing = publish_version(
        game,
        candidate,
        expected_state=ExpectedPublishState(
            current_version_id=str(first.id),
            leaderboard_epoch=1,
            target_version_id=None,
        ),
    )
    mismatched = publish_version(
        game,
        candidate,
        expected_state=ExpectedPublishState(
            current_version_id=str(first.id),
            leaderboard_epoch=1,
            target_version_id=str(other.id),
        ),
    )

    assert missing.reason == "V_PUBLISH_STATE_CHANGED"
    assert mismatched.reason == "V_PUBLISH_STATE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_PUBLISHED,
            object_id=game.id,
        ).count()
        == published_before
    )


@pytest.mark.django_db
def test_expected_target_mismatch_is_stale_for_rollback_and_already_current() -> None:
    game = _game("expected_target_rollback")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    current_entry = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_id=game.id,
    ).count()

    already = publish_version(
        game,
        first,
        expected_state=ExpectedPublishState(
            current_version_id=str(first.id),
            leaderboard_epoch=1,
            target_version_id=str(_version(game, "9.0.0").id),
        ),
    )
    assert already.reason == "V_PUBLISH_STATE_CHANGED"

    second = _version(game, "2.0.0")
    assert publish_version(game, second).ok
    stale = rollback_version(
        game,
        first,
        expected_state=ExpectedPublishState(
            current_version_id=str(second.id),
            leaderboard_epoch=1,
            target_version_id=str(second.id),
        ),
    )
    assert stale.reason == "V_PUBLISH_STATE_CHANGED"
    game.refresh_from_db()
    assert game.current_version_id == second.id
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_PUBLISHED,
            object_id=game.id,
        ).count()
        == current_entry + 1
    )


@pytest.mark.django_db
def test_crm_publish_rejects_missing_and_mismatched_target() -> None:
    game = _game("crm_expected_target")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0")
    other = _version(game, "3.0.0")
    _reviewer_obj, client = _staff_client()
    url = reverse("crm:game_publish", args=[game.id])
    published_before = AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_id=game.id,
    ).count()

    missing_payload = _expected(game, candidate)
    missing_payload.pop("expected_target_version_id")
    missing = client.post(
        url,
        {"version_id": str(candidate.id), **missing_payload},
        follow=True,
    )
    assert "Состояние игры изменилось" in missing.content.decode()

    mismatched = client.post(
        url,
        {
            "version_id": str(candidate.id),
            **_expected(game, candidate),
            "expected_target_version_id": str(other.id),
        },
        follow=True,
    )
    assert "Состояние игры изменилось" in mismatched.content.decode()

    game.refresh_from_db()
    assert game.current_version_id == first.id
    assert (
        AdminAuditLog.objects.filter(
            action=AdminAuditLog.ACTION_GAME_PUBLISHED,
            object_id=game.id,
        ).count()
        == published_before
    )


@pytest.mark.django_db
def test_wizard_rejects_mismatched_expected_target() -> None:
    game = _game("wizard_expected_target")
    first = _version(game, "1.0.0", reviewed=True)
    assert publish_version(game, first).ok
    candidate = _version(game, "2.0.0")
    other = _version(game, "3.0.0")
    _staff, client = _staff_client()
    draft = GameImportDraft.objects.create(
        package_hash="3" * 64,
        status=GameImportDraft.STATUS_IMPORTED,
        game=game,
        version=candidate,
    )

    response = client.post(
        reverse("crm:wizard_publish", args=[draft.id]),
        {
            "version_id": str(candidate.id),
            **_expected(game, candidate),
            "expected_target_version_id": str(other.id),
        },
    )

    assert response.status_code == 200
    assert "Состояние игры изменилось" in response.content.decode()
    game.refresh_from_db()
    draft.refresh_from_db()
    assert game.current_version_id == first.id
    assert draft.status == GameImportDraft.STATUS_IMPORTED
