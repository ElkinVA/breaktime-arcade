"""Claim due releases briefly, then publish under a fenced database transaction."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Game, GameVersion
from apps.crm.permissions import GAMES_PUBLISH, has_capability
from apps.crm.services.audit import record_audit
from apps.pipeline.models import GameImportDraft, GameVersionCandidate
from apps.pipeline.models import GameScheduledPublication as Schedule
from apps.pipeline.services import publishing as pub
from apps.pipeline.services.review import inspect_manual_review
from apps.pipeline.services.snapshot import (
    MaterializationError,
    effective_catalog_hash,
    unresolved_conflicts,
    verify_snapshot_assets,
)

logger = logging.getLogger(__name__)
Status = Schedule.Status
MAX_ATTEMPTS = 5
LEASE = timedelta(minutes=15)
GRACE = timedelta(hours=6)
BATCH = 20


def _owner(actor: User | None) -> bool:
    return bool(
        actor
        and actor.is_active
        and actor.totp_confirmed_at
        and has_capability(actor, GAMES_PUBLISH)
    )


def _audit(
    row: Schedule, action: str, before: str, *, actor: User | None = None, ip: str | None = None
) -> None:
    record_audit(
        actor=actor,
        action=f"game.schedule_{action}",
        object_type="game",
        object_id=row.game_id,
        before={"status": before},
        after={
            "schedule_id": str(row.pk),
            "status": row.status,
            "version_id": row.gate_snapshot["target"],
            "publish_at": row.publish_at.isoformat(),
            "epoch_decision": row.epoch_decision,
            "attempt": row.attempts,
            "expected_epoch": row.expected_leaderboard_epoch,
            "expected_current": str(row.expected_current_version_id or ""),
        },
        reason=row.result_reason,
        ip=ip,
    )


def _snapshot(game: Game, version: GameVersion) -> dict[str, Any]:
    candidate = GameVersionCandidate.objects.select_for_update().filter(version=version).first()
    catalog = getattr(version, "catalog", None)
    if catalog and catalog.legacy_snapshot:
        raise MaterializationError("V_LEGACY_SNAPSHOT_INCOMPLETE")
    if not catalog or not catalog.catalog_hash:
        raise MaterializationError("V_SNAPSHOT_HASH_MISSING")
    digest = effective_catalog_hash(game, version, candidate)
    if candidate:
        if candidate.game_id != game.id or candidate.status != GameVersionCandidate.STATUS_READY:
            raise MaterializationError("V_CANDIDATE_NOT_READY")
        if unresolved_conflicts(candidate):
            raise MaterializationError("V_CANDIDATE_CONFLICT_UNRESOLVED")
        if digest != candidate.effective_catalog_hash:
            raise MaterializationError("V_CANDIDATE_OVERRIDE_CHANGED")
    review = inspect_manual_review(version).evidence
    return {
        "target": str(version.pk),
        "semver": version.semver,
        "runtime": version.runtime_hash,
        "rules": list(pub.score_rules(version)),
        "current_rules": list(pub.current_score_rules(game)),
        "catalog": digest,
        "candidate": str(candidate.pk) if candidate else None,
        "review": review.audit_id if review else None,
    }


@transaction.atomic
def create_schedule(
    game: Game,
    version: GameVersion,
    publish_at: datetime,
    *,
    actor: User | None,
    expected: pub.ExpectedPublishState | None,
    decision: str,
    key: UUID | None,
    ip: str | None,
) -> pub.PublishResult:
    def reject(reason: str) -> pub.PublishResult:
        return pub.PublishResult(ok=False, reason=reason)

    locked = Game.objects.select_for_update().get(pk=game.pk)
    target = GameVersion.objects.select_for_update().filter(pk=version.pk, game=locked).first()
    if not target:
        return reject("V_VERSION_NOT_IN_GAME")
    if key and _owner(actor):
        prior = Schedule.objects.filter(idempotency_key=key).first()
        if prior:
            if (
                prior.game_id == locked.pk
                and prior.requested_by == actor
                and prior.target_version_id == target.id
                and prior.publish_at == publish_at
                and prior.epoch_decision == decision
                and prior.status == Status.PENDING
            ):
                return pub.PublishResult(ok=True, reason="ALREADY_SCHEDULED")
            return reject("V_SCHEDULE_CONFLICT")
    if pub._validation_blockers(target):
        return reject("V_VALIDATION_BLOCKED")
    if not pub.autotest_passed(target):
        return reject("V_AUTOTEST_FAILED")
    blocked = pub._mandatory_gates(game=locked, version=target, epoch_decision=decision)
    if blocked:
        return blocked
    if decision == pub.EPOCH_DECISION_CANCEL:
        return reject("V_EPOCH_DECISION_CANCELLED")
    if not _owner(actor) or not key:
        return reject("V_SCHEDULE_UNAUTHORIZED")
    if (
        not expected
        or not pub.expected_state_matches(locked, expected, target)
        or locked.current_version_id == target.pk
    ):
        return reject("V_PUBLISH_STATE_CHANGED")
    if locked.status in (Game.STATUS_HIDDEN, Game.STATUS_ARCHIVED):
        return reject("V_SCHEDULE_HIDDEN")
    if timezone.is_naive(publish_at) or publish_at <= timezone.now():
        return reject("V_SCHEDULE_TIME")
    try:
        snapshot = _snapshot(locked, target)
        verify_snapshot_assets(target)
    except MaterializationError as exc:
        return reject(exc.code)
    snapshot["browser_required"] = bool(settings.PUBLISH_REQUIRE_BROWSER_AUTOTEST)
    try:
        with transaction.atomic():
            row = Schedule.objects.create(
                game=locked,
                target_version=target,
                publish_at=publish_at,
                expected_current_version_id=locked.current_version_id,
                expected_game_status=locked.status,
                expected_leaderboard_epoch=locked.leaderboard_epoch,
                epoch_decision=decision,
                requested_by=actor,
                idempotency_key=key,
                gate_snapshot=snapshot,
            )
    except IntegrityError:
        return reject("V_SCHEDULE_CONFLICT")
    _audit(row, "created", "", actor=actor, ip=ip)
    return pub.PublishResult(ok=True, game=locked, version=target)


def _finish(
    row: Schedule,
    status: str,
    reason: str,
    now: datetime,
    *,
    actor: User | None = None,
    ip: str | None = None,
) -> None:
    # The caller holds the schedule lock until both audit and state commit.
    before = row.status
    row.status = status
    row.result_reason = reason
    row.claim_id = None
    row.claim_expires_at = None
    row.finished_at = now if status != Status.PENDING else None
    row.next_attempt_at = (
        now + timedelta(minutes=2 ** (row.attempts - 1)) if status == Status.PENDING else None
    )
    row.save()
    _audit(row, "retried" if status == Status.PENDING else status, before, actor=actor, ip=ip)


@transaction.atomic
def cancel_schedule(
    game_id: UUID, schedule_id: UUID, actor: User | None, ip: str | None = None
) -> bool:
    if not _owner(actor):
        return False
    row = Schedule.objects.select_for_update().filter(pk=schedule_id, game_id=game_id).first()
    if not row or row.status != Status.PENDING:
        return False
    _finish(row, Status.CANCELLED, "", timezone.now(), actor=actor, ip=ip)
    return True


def _retry(row: Schedule, now: datetime, reason: str) -> None:
    _finish(row, Status.PENDING if row.attempts < MAX_ATTEMPTS else Status.FAILED, reason, now)


@transaction.atomic
def claim_due(now: datetime) -> list[tuple[UUID, UUID]]:
    rows = Schedule.objects.select_for_update(skip_locked=True)
    for stale in rows.filter(status=Status.RUNNING, claim_expires_at__lte=now).order_by(
        "claim_expires_at"
    )[:BATCH]:
        _retry(stale, now, "V_SCHEDULE_LEASE_EXPIRED")
    claims = []
    due = (
        rows.filter(status=Status.PENDING, publish_at__lte=now)
        .filter(Q(next_attempt_at=None) | Q(next_attempt_at__lte=now))
        .order_by("publish_at", "pk")
    )
    for row in due[:BATCH]:
        if row.publish_at < now - GRACE:
            _finish(row, Status.EXPIRED, "V_SCHEDULE_EXPIRED", now)
            continue
        token = uuid4()
        row.claim_id = token
        row.claim_expires_at = now + LEASE
        row.started_at = now
        row.attempts += 1
        row.status = Status.RUNNING
        row.result_reason = ""
        row.next_attempt_at = None
        row.save()
        _audit(row, "started", Status.PENDING)
        claims.append((row.pk, token))
    return claims


@transaction.atomic
def execute_claim(pk: UUID, token: UUID, now: datetime) -> None:
    row = (
        Schedule.objects.select_for_update()
        .filter(pk=pk, status=Status.RUNNING, claim_id=token, claim_expires_at__gt=now)
        .first()
    )
    if not row:
        return
    if row.publish_at < now - GRACE:
        _finish(row, Status.EXPIRED, "V_SCHEDULE_EXPIRED", now)
        return
    if row.target_version_id is None:
        _finish(row, Status.FAILED, "V_VERSION_NOT_IN_GAME", now)
        return
    if row.requested_by_id is None:
        _finish(row, Status.FAILED, "V_SCHEDULE_UNAUTHORIZED", now)
        return
    game = Game.objects.select_for_update().get(pk=row.game_id)
    target = (
        GameVersion.objects.select_for_update().filter(pk=row.target_version_id, game=game).first()
    )
    actor = User.objects.select_for_update().filter(pk=row.requested_by_id).first()
    if not _owner(actor):
        _finish(row, Status.FAILED, "V_SCHEDULE_UNAUTHORIZED", now)
        return
    if not target or row.gate_snapshot["target"] != str(target.pk):
        _finish(row, Status.FAILED, "V_VERSION_NOT_IN_GAME", now)
        return
    expected = pub.ExpectedPublishState(
        str(row.expected_current_version_id) if row.expected_current_version_id else None,
        row.expected_leaderboard_epoch,
        str(target.pk),
    )
    if game.status != row.expected_game_status or not pub.expected_state_matches(
        game, expected, target
    ):
        _finish(row, Status.FAILED, "V_PUBLISH_STATE_CHANGED", now)
        return
    try:
        actual = _snapshot(game, target)
    except MaterializationError as exc:
        _finish(row, Status.FAILED, exc.code, now)
        return
    if any(row.gate_snapshot.get(k) != v for k, v in actual.items()):
        _finish(row, Status.FAILED, "V_CANDIDATE_OVERRIDE_CHANGED", now)
        return
    if row.gate_snapshot["browser_required"] and not pub.autotest_passed(
        target, require_browser=True, now=now
    ):
        _finish(row, Status.FAILED, "V_AUTOTEST_FAILED", now)
        return
    result = pub.publish_version(
        game,
        target,
        actor=actor,
        expected_state=expected,
        epoch_decision=row.epoch_decision,
        now=now,
    )
    if result.ok:
        GameImportDraft.objects.filter(
            game=game, version=target, status=GameImportDraft.STATUS_IMPORTED
        ).update(status=GameImportDraft.STATUS_PUBLISHED, updated_at=now)
    _finish(row, Status.PUBLISHED if result.ok else Status.FAILED, result.reason, now, actor=actor)


def run_due() -> int:
    claims = claim_due(timezone.now())
    for pk, token in claims:
        try:
            execute_claim(pk, token, timezone.now())
        except Exception:
            logger.exception("Scheduled publication interrupted: %s", pk)
            with transaction.atomic():
                row = (
                    Schedule.objects.select_for_update()
                    .filter(pk=pk, status=Status.RUNNING, claim_id=token)
                    .first()
                )
                if row:
                    _retry(row, timezone.now(), "V_SCHEDULE_INTERRUPTED")
    return len(claims)
