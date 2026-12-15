"""Target binding, lifecycle, recovery and CRM authorization."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone
from test_publish_gate_hardening import _expected, _game, _staff_client, _version

from apps.accounts.models import StaffRole
from apps.catalog.models import Game
from apps.crm.models import AdminAuditLog
from apps.pipeline.models import GameImportDraft
from apps.pipeline.models import GameScheduledPublication as Schedule
from apps.pipeline.services import publishing as pub
from apps.pipeline.services import scheduling as service
from apps.pipeline.tasks import publish_due_scheduled_games

pytestmark = pytest.mark.django_db


def _schedule(owner, game, version, when, **kwargs):
    return pub.schedule_publish(
        game,
        version,
        when,
        actor=owner,
        expected_state=pub.ExpectedPublishState(
            str(game.current_version_id) if game.current_version_id else None,
            game.leaderboard_epoch,
            str(version.pk),
        ),
        idempotency_key=kwargs.pop("key", uuid4()),
        **kwargs,
    )


@pytest.fixture
def setup_release():
    owner, client = _staff_client()
    game = _game()
    target = _version(game, "1.0.0", reviewed=True)
    when = timezone.now() + timedelta(hours=1)
    return owner, client, game, target, when


def test_schedule_replay_and_atomic_release(setup_release):
    owner, _, game, target, when = setup_release
    key = uuid4()
    assert _schedule(owner, game, target, when, key=key).ok
    assert _schedule(owner, game, target, when, key=key).ok
    assert not _schedule(owner, game, target, when + timedelta(hours=1), key=key).ok
    assert not _schedule(owner, game, target, when).ok
    row = Schedule.objects.get()
    assert service.claim_due(when - timedelta(seconds=1)) == []
    [(pk, token)] = service.claim_due(when)
    assert service.claim_due(when) == []
    assert not service.cancel_schedule(game.pk, row.pk, owner)
    service.execute_claim(pk, token, when)
    service.execute_claim(pk, token, when)
    game.refresh_from_db()
    row.refresh_from_db()
    assert row.status == "published", row.result_reason
    assert game.current_version_id == target.pk
    for event in ("schedule_created", "schedule_started", "published", "schedule_published"):
        assert AdminAuditLog.objects.filter(action="game." + event).count() == 1


@pytest.mark.parametrize("change", ["epoch", "status", "actor", "browser"])
def test_recheck_before_release(setup_release, change, settings):
    owner, _, game, target, when = setup_release
    assert _schedule(owner, game, target, when).ok
    if change == "epoch":
        Game.objects.filter(pk=game.pk).update(leaderboard_epoch=game.leaderboard_epoch + 1)
    elif change == "status":
        Game.objects.filter(pk=game.pk).update(status=Game.STATUS_HIDDEN)
    elif change == "actor":
        owner.crm_role = StaffRole.EDITOR
        owner.save(update_fields=["crm_role"])
    else:
        settings.PUBLISH_REQUIRE_BROWSER_AUTOTEST = True
    [claim] = service.claim_due(when)
    service.execute_claim(*claim, when)
    game.refresh_from_db()
    assert game.current_version_id is None
    assert Schedule.objects.get().status == "failed"


def test_expiry_and_lease_recovery(setup_release):
    owner, _, game, target, when = setup_release
    assert _schedule(owner, game, target, when).ok
    [claim] = service.claim_due(when)
    later = when + service.LEASE
    assert service.claim_due(later) == []
    row = Schedule.objects.get()
    assert row.status == "pending"
    [replacement] = service.claim_due(row.next_attempt_at)
    service.execute_claim(*claim, row.next_attempt_at)
    assert Schedule.objects.get().status == "running"
    service.execute_claim(*replacement, row.next_attempt_at)
    assert Schedule.objects.get().status == "published"


def test_missed_window_and_invalid_time(setup_release):
    owner, _, game, target, when = setup_release
    assert not _schedule(owner, game, target, timezone.now()).ok
    assert not _schedule(owner, game, target, when.replace(tzinfo=None)).ok
    assert _schedule(owner, game, target, when).ok
    assert service.claim_due(when + service.GRACE + timedelta(seconds=1)) == []
    assert Schedule.objects.get().status == "expired"


def test_worker_retries_without_committing_partial_publication(setup_release, monkeypatch):
    owner, _, game, target, when = setup_release
    assert _schedule(owner, game, target, when).ok
    now = timezone.now()
    Schedule.objects.update(publish_at=now)
    audit = service.record_audit

    def fail(**kwargs):
        if kwargs["action"] == "game.schedule_published":
            raise RuntimeError("publication audit unavailable")
        return audit(**kwargs)

    monkeypatch.setattr(service, "record_audit", fail)
    assert publish_due_scheduled_games() == 1
    game.refresh_from_db()
    assert game.current_version_id is None
    assert Schedule.objects.get().status == "pending"
    assert not AdminAuditLog.objects.filter(action="game.published").exists()
    Schedule.objects.update(next_attempt_at=now, attempts=service.MAX_ATTEMPTS - 1)
    assert publish_due_scheduled_games() == 1
    assert Schedule.objects.get().status == "failed"


def test_epoch_only_changes_on_execution(setup_release):
    owner, _, game, first, when = setup_release
    assert pub.publish_version(game, first).ok
    epoch = game.leaderboard_epoch
    target = _version(game, "2.0.0", direction="lower_is_better")
    assert not _schedule(owner, game, target, when).ok
    assert not _schedule(owner, game, target, when, epoch_decision="cancel").ok
    assert _schedule(owner, game, target, when, epoch_decision="new_epoch").ok
    game.refresh_from_db()
    assert game.leaderboard_epoch == epoch
    [claim] = service.claim_due(when)
    service.execute_claim(*claim, when)
    game.refresh_from_db()
    assert game.leaderboard_epoch == epoch + 1
    assert game.current_version_id == target.pk


def test_wizard_and_scoped_cancel(setup_release):
    owner, client, game, target, when = setup_release
    draft = GameImportDraft.objects.create(
        game=game, version=target, status="imported", package_hash="a" * 64
    )
    url = reverse("crm:wizard_publish", args=[draft.pk])
    page = client.get(url)
    assert b"crm-schedule-submit" in page.content
    data = {
        "operation": "schedule",
        "schedule_key": str(page.context["schedule_key"]),
        "version_id": str(target.pk),
        "publish_at": when.strftime("%Y-%m-%dT%H:%M"),
        **_expected(game, target),
    }
    assert client.post(url, {**data, "operation": "now"}).status_code == 200
    assert client.post(url, data).status_code == 302
    game.refresh_from_db()
    assert game.current_version_id is None
    row = Schedule.objects.get()
    assert b"schedule-cancel" in client.get(reverse("crm:game_detail", args=[game.pk])).content
    cancel = reverse("crm:game_cancel_schedule", args=[game.pk, row.pk])
    assert client.get(cancel).status_code == 405
    client.post(reverse("crm:game_cancel_schedule", args=[uuid4(), row.pk]))
    assert Schedule.objects.get().status == "pending"
    assert client.post(cancel).status_code == 302
    assert Schedule.objects.get().status == "cancelled"
    assert not service.claim_due(when)


def test_schedule_requires_elevation_csrf_and_owner(setup_release):
    from django.test import Client

    owner, client, game, target, when = setup_release
    draft = GameImportDraft.objects.create(
        game=game, version=target, status="imported", package_hash="a" * 64
    )
    url = reverse("crm:wizard_publish", args=[draft.pk])
    data = {
        "operation": "schedule",
        "schedule_key": str(uuid4()),
        "version_id": str(target.pk),
        "publish_at": when.strftime("%Y-%m-%dT%H:%M"),
        **_expected(game, target),
    }
    guarded = Client(enforce_csrf_checks=True)
    guarded.cookies = client.cookies
    assert guarded.post(url, data).status_code == 403
    session = client.session
    session.pop("crm_step_up_at")
    session.save()
    assert client.post(url, data).status_code == 200
    owner.crm_role = StaffRole.EDITOR
    owner.save(update_fields=["crm_role"])
    assert client.post(url, data).status_code == 403
    assert not Schedule.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_only_one_worker_claims_a_release(setup_release):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    owner, _, game, target, when = setup_release
    assert _schedule(owner, game, target, when).ok
    sync = Barrier(2)

    def claim():
        try:
            sync.wait(timeout=10)
            return service.claim_due(when)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    assert sorted(map(len, results)) == [0, 1]
    assert Schedule.objects.get().attempts == 1


def test_owner_sees_retry_delay_and_failure(setup_release):
    owner, client, game, target, when = setup_release
    assert _schedule(owner, game, target, when).ok
    url = reverse("crm:game_detail", args=[game.pk])
    row = Schedule.objects.get()
    page = client.get(url).content.decode()
    assert "МСК" in page and "UTC" in page
    assert "schedule-delayed" not in page
    Schedule.objects.update(publish_at=timezone.now() - timedelta(minutes=5))
    assert "schedule-delayed" in client.get(url).content.decode()
    assert len(service.claim_due(timezone.now())) == 1
    assert "Выполняется проверка" in client.get(url).content.decode()
    Schedule.objects.update(claim_expires_at=timezone.now() - timedelta(seconds=1))
    assert "schedule-delayed" in client.get(url).content.decode()
    assert service.claim_due(timezone.now()) == []
    page = client.get(url).content.decode()
    assert "schedule-retry" in page and "schedule-delayed" not in page
    assert f"1 из {service.MAX_ATTEMPTS}" in page
    assert "schedule-cancel" in page
    row.refresh_from_db()
    Game.objects.filter(pk=game.pk).update(leaderboard_epoch=game.leaderboard_epoch + 1)
    [claim] = service.claim_due(row.next_attempt_at)
    service.execute_claim(*claim, row.next_attempt_at)
    page = client.get(url).content.decode()
    assert "schedule-failure" in page and "назначьте выпуск заново" in page
    assert "schedule-cancel" not in page and "schedule-retry" not in page
