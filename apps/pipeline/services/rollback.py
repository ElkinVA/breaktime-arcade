"""Safe rollback to a previously published version (§2.11.4, §2.14.9).

A rollback is not a way around publication checks: the target must already
appear in the append-only publication history, must pass validation and the
autotest gate, and a target with different score rules requires the same
explicit owner epoch decision as a forward publication.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction

from apps.catalog.models import Game, GameVersion
from apps.pipeline.services.publishing import (
    ALREADY_CURRENT,
    EPOCH_DECISION_CANCEL,
    EPOCH_DECISION_NEW,
    EPOCH_DECISIONS,
    V_SLUG_CONFLICT,
    ExpectedPublishState,
    _record_epoch_decision,
    _record_publication,
    _validation_blockers,
    autotest_passed,
    current_score_rules,
    expected_state_matches,
    score_rules,
)
from apps.pipeline.services.snapshot import (
    MaterializationError,
    materialize_version,
)
from apps.pipeline.validation.codes import (
    V_EPOCH_DECISION_CANCELLED,
    V_EPOCH_DECISION_INVALID,
    V_EPOCH_DECISION_REQUIRED,
    V_PUBLISH_STATE_CHANGED,
)

ROLLBACK_STATUSES = {Game.STATUS_PUBLISHED, Game.STATUS_HIDDEN, Game.STATUS_ARCHIVED}


@dataclass(slots=True)
class RollbackResult:
    ok: bool
    reason: str = ""
    game: Game | None = None
    version: GameVersion | None = None
    epoch_decision_required: bool = False
    epoch_decision: str = ""
    previous_epoch: int | None = None
    new_epoch: int | None = None


def _was_published(game: Game, target: GameVersion) -> bool:
    from apps.crm.models import AdminAuditLog

    return AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_GAME_PUBLISHED,
        object_type="game",
        object_id=game.id,
        after_data__current_version_id=str(target.id),
    ).exists()


def rollback_version(
    game: Game,
    target: GameVersion,
    *,
    actor: Any | None = None,
    ip: str | None = None,
    epoch_decision: str | None = None,
    expected_state: ExpectedPublishState | None = None,
) -> RollbackResult:
    if target.game_id != game.id:
        return RollbackResult(ok=False, reason="V_VERSION_NOT_IN_GAME", game=game, version=target)
    decision = (epoch_decision or "").strip()
    with transaction.atomic():
        locked = Game.objects.select_for_update().get(pk=game.pk)
        current = GameVersion.objects.select_for_update().get(pk=target.pk)
        if current.game_id != locked.id:
            return RollbackResult(
                ok=False, reason="V_VERSION_NOT_IN_GAME", game=locked, version=current
            )
        if locked.status not in ROLLBACK_STATUSES:
            return RollbackResult(
                ok=False, reason="V_GAME_NOT_PUBLISHED", game=locked, version=current
            )
        if not expected_state_matches(locked, expected_state, current):
            return RollbackResult(
                ok=False,
                reason=V_PUBLISH_STATE_CHANGED,
                game=locked,
                version=current,
            )
        if locked.current_version_id == current.id:
            # A repeated rollback of a published game is already complete; keep
            # the journal and epoch unchanged. Draft/review status keeps the
            # normal rollback-unavailable result above.
            return RollbackResult(
                ok=True,
                reason=ALREADY_CURRENT,
                game=locked,
                version=current,
                previous_epoch=locked.leaderboard_epoch,
                new_epoch=locked.leaderboard_epoch,
            )
        if not _was_published(locked, current):
            return RollbackResult(ok=False, reason="V_NOT_PUBLISHED", game=locked, version=current)
        if _validation_blockers(current):
            return RollbackResult(
                ok=False, reason="V_VALIDATION_BLOCKED", game=locked, version=current
            )
        if not autotest_passed(current, require_browser=False):
            return RollbackResult(
                ok=False, reason="V_AUTOTEST_FAILED", game=locked, version=current
            )

        previous_epoch = locked.leaderboard_epoch
        rules_before = current_score_rules(locked)
        rules_after = score_rules(current)
        rules_changed = rules_before != rules_after
        if not rules_changed:
            # Same rule as forward publication: a non-empty decision without
            # a rule change is invalid and must not be audited.
            if decision:
                return RollbackResult(
                    ok=False, reason=V_EPOCH_DECISION_INVALID, game=locked, version=current
                )
        elif not decision:
            return RollbackResult(
                ok=False,
                reason=V_EPOCH_DECISION_REQUIRED,
                game=locked,
                version=current,
                epoch_decision_required=True,
            )
        elif decision not in EPOCH_DECISIONS:
            return RollbackResult(
                ok=False,
                reason=V_EPOCH_DECISION_INVALID,
                game=locked,
                version=current,
                epoch_decision_required=True,
                epoch_decision=decision,
            )

        new_epoch = (
            previous_epoch + 1
            if rules_changed and decision == EPOCH_DECISION_NEW
            else previous_epoch
        )
        before = {
            "status": locked.status,
            "current_version_id": (
                str(locked.current_version_id) if locked.current_version_id else None
            ),
            "leaderboard_epoch": previous_epoch,
            "score_rules": {"direction": rules_before[0], "schemaVersion": rules_before[1]},
        }
        extra_after: dict[str, Any] = {
            "score_rules": {"direction": rules_after[0], "schemaVersion": rules_after[1]},
        }
        if rules_changed:
            _record_epoch_decision(
                game=locked,
                version=current,
                decision=decision,
                previous_epoch=previous_epoch,
                new_epoch=new_epoch,
                rules_before=rules_before,
                rules_after=rules_after,
                actor=actor,
                ip=ip,
            )
            if decision == EPOCH_DECISION_CANCEL:
                game.refresh_from_db()
                return RollbackResult(
                    ok=False,
                    reason=V_EPOCH_DECISION_CANCELLED,
                    game=game,
                    version=current,
                    epoch_decision_required=True,
                    epoch_decision=decision,
                    previous_epoch=previous_epoch,
                    new_epoch=previous_epoch,
                )
            extra_after.update(
                {
                    "epoch_decision": decision,
                    "previous_leaderboard_epoch": previous_epoch,
                    "new_leaderboard_epoch": new_epoch,
                }
            )

        catalog = getattr(current, "catalog", None)
        if catalog is not None:
            try:
                with transaction.atomic():
                    # Rollback keeps today's game-level override flags; conflict
                    # decisions made for that version's forward publication are
                    # historical and must not be replayed here.
                    materialize_version(locked, current, None, publish_publicly=False)
            except IntegrityError:
                transaction.set_rollback(True)
                return RollbackResult(
                    ok=False, reason=V_SLUG_CONFLICT, game=locked, version=current
                )
            except MaterializationError as exc:
                transaction.set_rollback(True)
                return RollbackResult(ok=False, reason=exc.code, game=locked, version=current)
            locked.score_direction = rules_after[0]
            locked.score_schema_version = rules_after[1]
            if rules_changed and decision == EPOCH_DECISION_NEW:
                locked.leaderboard_epoch = new_epoch
            locked.save(
                update_fields=[
                    "score_direction",
                    "score_schema_version",
                    "leaderboard_epoch",
                    "updated_at",
                ]
            )
        else:
            locked.current_version = current
            locked.score_direction = rules_after[0]
            locked.score_schema_version = rules_after[1]
            if rules_changed and decision == EPOCH_DECISION_NEW:
                locked.leaderboard_epoch = new_epoch
            locked.save(
                update_fields=[
                    "current_version",
                    "score_direction",
                    "score_schema_version",
                    "leaderboard_epoch",
                    "updated_at",
                ]
            )
        _record_publication(
            action="game.rolled_back",
            game=locked,
            version=current,
            before=before,
            actor=actor,
            ip=ip,
            extra_after=extra_after,
        )
    game.refresh_from_db()
    return RollbackResult(
        ok=True,
        game=game,
        version=current,
        epoch_decision=decision,
        previous_epoch=previous_epoch,
        new_epoch=locked.leaderboard_epoch,
    )
