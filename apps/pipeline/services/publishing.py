"""Publication of an immutable version (§2.11.4, §2.14.9).

Publication is a single atomic switch of ``Game.current_version``. A version
is publishable only when validation has no blockers, the autotest report is
green, the mandatory first-version manual review is complete, and any change
to ``score.direction``/``score.schemaVersion`` has an explicit owner epoch
decision. ``force`` only bypasses validation/autotest; it never bypasses the
mandatory review or epoch gates.

Repeating a completed publication is an idempotent no-op: the audit journal
and leaderboard epoch are left untouched. CRM callers also pass the state the
owner saw (``ExpectedPublishState``); it is only a token and is compared with
the locked ``Game`` row inside the transaction, so a decision made for a stale
card cannot be applied to a newer game state.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.catalog.models import Game, GameVersion
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services.artifacts import runtime_path as artifact_runtime_path
from apps.pipeline.services.review import (
    V_MANUAL_REVIEW_EVIDENCE_INVALID,
    inspect_manual_review,
)
from apps.pipeline.services.snapshot import (
    MaterializationError,
    effective_catalog_hash,
    materialize_version,
    promote_candidate_runtime,
    unresolved_conflicts,
    verify_snapshot_assets,
)
from apps.pipeline.validation.codes import (
    V_EPOCH_DECISION_CANCELLED,
    V_EPOCH_DECISION_INVALID,
    V_EPOCH_DECISION_REQUIRED,
    V_MANUAL_REVIEW_REQUIRED,
    V_PUBLISH_STATE_CHANGED,
)
from apps.pipeline.validation.score import normalize_score_schema_version

V_CANDIDATE_NOT_READY = "V_CANDIDATE_NOT_READY"
V_CANDIDATE_CONFLICT_UNRESOLVED = "V_CANDIDATE_CONFLICT_UNRESOLVED"
V_CANDIDATE_OVERRIDE_CHANGED = "V_CANDIDATE_OVERRIDE_CHANGED"
V_RUNTIME_UNAVAILABLE = "V_RUNTIME_UNAVAILABLE"
V_SLUG_CONFLICT = "V_SLUG_CONFLICT"
V_LEGACY_SNAPSHOT_INCOMPLETE = "V_LEGACY_SNAPSHOT_INCOMPLETE"
V_SNAPSHOT_HASH_MISSING = "V_SNAPSHOT_HASH_MISSING"

EPOCH_DECISION_NEW = "new_epoch"
EPOCH_DECISION_CANCEL = "cancel"
EPOCH_DECISIONS = frozenset({EPOCH_DECISION_NEW, EPOCH_DECISION_CANCEL})

# Result reason for a repeated request whose target is already current. It is
# a successful no-op, not a validation failure.
ALREADY_CURRENT = "ALREADY_CURRENT"


@dataclass(frozen=True, slots=True)
class ExpectedPublishState:
    """The game state the owner saw when choosing an epoch decision.

    This is only an expected-state token supplied by the CRM form. The
    authoritative values are always re-read from the locked ``Game`` row.
    """

    current_version_id: str | None
    leaderboard_epoch: int
    target_version_id: str | None = None


def expected_state_matches(
    game: Game,
    expected: ExpectedPublishState | None,
    target: GameVersion,
) -> bool:
    """True only when the token matches the locked game and the target version."""
    if expected is None:
        return True
    if expected.target_version_id is None or expected.target_version_id != str(target.id):
        return False
    actual_current = str(game.current_version_id) if game.current_version_id else None
    return (
        expected.current_version_id == actual_current
        and expected.leaderboard_epoch == game.leaderboard_epoch
    )


@dataclass(slots=True)
class PublishResult:
    ok: bool
    reason: str = ""
    game: Game | None = None
    version: GameVersion | None = None
    manual_review_required: bool = False
    epoch_decision_required: bool = False
    epoch_decision: str = ""
    previous_epoch: int | None = None
    new_epoch: int | None = None


def _record_publication(
    *,
    action: str,
    game: Game,
    version: GameVersion,
    before: dict[str, Any],
    actor: Any | None,
    ip: str | None,
    extra_after: dict[str, Any] | None = None,
) -> None:
    from apps.crm.services.audit import record_audit

    after = {
        "status": game.status,
        "current_version_id": str(version.id),
        "semver": version.semver,
        "leaderboard_epoch": game.leaderboard_epoch,
        "manual_review_by_id": (
            str(version.manual_review_by_id) if version.manual_review_by_id else None
        ),
        "manual_review_at": (
            version.manual_review_at.isoformat() if version.manual_review_at else None
        ),
    }
    if extra_after:
        after.update(extra_after)
    record_audit(
        actor=actor,
        action=action,
        object_type="game",
        object_id=game.id,
        before=before,
        after=after,
        ip=ip,
    )


def _record_epoch_decision(
    *,
    game: Game,
    version: GameVersion,
    decision: str,
    previous_epoch: int,
    new_epoch: int,
    rules_before: tuple[str, int],
    rules_after: tuple[str, int],
    actor: Any | None,
    ip: str | None,
) -> None:
    """Append the owner decision even when the decision is cancellation."""
    from apps.crm.models import AdminAuditLog
    from apps.crm.services.audit import record_audit

    record_audit(
        actor=actor,
        action=AdminAuditLog.ACTION_GAME_EPOCH_DECISION,
        object_type="game",
        object_id=game.id,
        before={
            "leaderboard_epoch": previous_epoch,
            "score_rules": {"direction": rules_before[0], "schemaVersion": rules_before[1]},
        },
        after={
            "leaderboard_epoch": new_epoch,
            "score_rules": {"direction": rules_after[0], "schemaVersion": rules_after[1]},
            "decision": decision,
            "version_id": str(version.id),
        },
        ip=ip,
    )


def _validation_blockers(version: GameVersion) -> int:
    report = version.validation_report or {}
    summary = report.get("summary") if isinstance(report, dict) else None
    if isinstance(summary, dict):
        value = summary.get("blocker", 0)
        if isinstance(value, int):
            return value
    return 0 if report.get("ok", True) else 1


_RUNTIME_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_REQUIRED_BROWSER_CHECKS = frozenset({"portal_page", "sdk_handshake", "page_errors"})
_REPORT_FUTURE_SKEW = timedelta(minutes=5)
_DEFAULT_REPORT_MAX_AGE_SECONDS = 7 * 24 * 60 * 60


def _report_generated_at(value: object) -> datetime | None:
    """Parse an ISO-8601 timestamp from immutable autotest evidence."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def _checks_green(value: object, *, required: frozenset[str]) -> bool:
    """True only for a non-empty check list where every check passed."""
    if not isinstance(value, list) or not value:
        return False
    names: set[str] = set()
    for item in value:
        if not isinstance(item, dict) or item.get("passed") is not True:
            return False
        name = item.get("name")
        if isinstance(name, str):
            names.add(name)
    return required <= names


def _browser_proof_valid(version: GameVersion, report: dict[str, Any], *, now: datetime) -> bool:
    """Validate that the report is fresh, complete and bound to this version.

    The report is immutable import evidence, but the publish gate still treats
    it as untrusted input: a bare ``{"passed": true}`` or a report for another
    runtime hash must never unlock production publication. Both the merged
    top level and the nested browser provenance have to agree on the exact
    runtime hash and the required SDK checks.
    """
    runtime_hash = str(getattr(version, "runtime_hash", "") or "")
    if not _RUNTIME_HASH_RE.fullmatch(runtime_hash):
        return False
    if report.get("runtime_hash") != runtime_hash:
        return False
    if report.get("kind") != "browser" or report.get("playwright") is not True:
        return False
    if report.get("passed") is not True or report.get("errors"):
        return False
    if not _checks_green(report.get("checks"), required=_REQUIRED_BROWSER_CHECKS):
        return False

    static = report.get("static")
    if (
        not isinstance(static, dict)
        or static.get("passed") is not True
        or static.get("kind") != "static"
        or not _checks_green(static.get("checks"), required=frozenset())
    ):
        return False

    browser = report.get("browser")
    if (
        not isinstance(browser, dict)
        or browser.get("passed") is not True
        or browser.get("kind") != "browser"
        or browser.get("playwright") is not True
        or browser.get("runtime_hash") != runtime_hash
        or browser.get("errors")
        or not _checks_green(browser.get("checks"), required=_REQUIRED_BROWSER_CHECKS)
    ):
        return False

    generated_at = _report_generated_at(report.get("generated_at"))
    if generated_at is None or generated_at != _report_generated_at(browser.get("generated_at")):
        return False
    if generated_at > now + _REPORT_FUTURE_SKEW:
        return False
    max_age = int(
        getattr(
            settings,
            "BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS",
            _DEFAULT_REPORT_MAX_AGE_SECONDS,
        )
    )
    if max_age <= 0:
        return False
    return generated_at >= now - timedelta(seconds=max_age)


def autotest_passed(
    version: GameVersion,
    *,
    require_browser: bool | None = None,
    now: datetime | None = None,
) -> bool:
    """Static checks always count; browser proof is required where configured.

    ``version.e2e_report`` is produced by the import pipeline. When the
    isolated browser runner is enabled, the report contains a merged static +
    browser result with ``playwright=True``; production requires that proof.
    Rollback passes ``require_browser=False``: the target already passed the
    historical publish gate and must stay available for incident recovery.
    """
    report = version.e2e_report
    if not isinstance(report, dict) or report.get("passed") is not True:
        return False
    if require_browser is None:
        require_browser = bool(getattr(settings, "PUBLISH_REQUIRE_BROWSER_AUTOTEST", False))
    if not require_browser:
        return True
    current = now or datetime.now(UTC)
    current = current.replace(tzinfo=UTC) if current.tzinfo is None else current.astimezone(UTC)
    return _browser_proof_valid(version, report, now=current)


def manual_review_complete(version: GameVersion) -> bool:
    """Review is complete only with valid immutable audit evidence."""
    return inspect_manual_review(version).evidence is not None


def score_rules(version: GameVersion) -> tuple[str, int]:
    """Normalize the two score fields that require an epoch decision."""
    manifest = version.manifest or {}
    score = manifest.get("score") if isinstance(manifest, dict) else None
    if not isinstance(score, dict):
        score = {}
    direction = str(score.get("direction", "higher_is_better"))
    # Invalid values fall back to 1 defensively; the importer rejects them
    # before a version can reach publication.
    schema_version = normalize_score_schema_version(score.get("schemaVersion")) or 1
    return direction, schema_version


def current_score_rules(game: Game) -> tuple[str, int]:
    """Rules of the current published version; Game fields only as fallback."""
    if game.current_version is not None:
        return score_rules(game.current_version)
    return game.score_direction, game.score_schema_version


def score_rules_changed(game: Game, version: GameVersion) -> bool:
    """True only for an update from a real current version with changed rules."""
    if game.current_version_id is None:
        return False
    return current_score_rules(game) != score_rules(version)


def _mandatory_gates(
    *,
    game: Game,
    version: GameVersion,
    epoch_decision: str,
) -> PublishResult | None:
    """Return a blocking result, or ``None`` when the mandatory gates pass."""
    if game.current_version_id is None:
        inspection = inspect_manual_review(version)
        if inspection.evidence is None:
            reason = (
                V_MANUAL_REVIEW_EVIDENCE_INVALID if inspection.invalid else V_MANUAL_REVIEW_REQUIRED
            )
            return PublishResult(
                ok=False,
                reason=reason,
                game=game,
                version=version,
                manual_review_required=True,
            )
    rules_changed = score_rules_changed(game, version)
    if not rules_changed:
        # A decision is only meaningful when the rules actually change. Any
        # non-empty value here (including new_epoch/cancel) is a stale or
        # forged form and must not produce an audit event or state change.
        if epoch_decision:
            return PublishResult(
                ok=False,
                reason=V_EPOCH_DECISION_INVALID,
                game=game,
                version=version,
            )
        return None
    if not epoch_decision:
        return PublishResult(
            ok=False,
            reason=V_EPOCH_DECISION_REQUIRED,
            game=game,
            version=version,
            epoch_decision_required=True,
        )
    if epoch_decision not in EPOCH_DECISIONS:
        return PublishResult(
            ok=False,
            reason=V_EPOCH_DECISION_INVALID,
            game=game,
            version=version,
            epoch_decision_required=True,
            epoch_decision=epoch_decision,
        )
    return None


def publish_version(
    game: Game,
    version: GameVersion,
    *,
    force: bool = False,
    now: datetime | None = None,
    actor: Any | None = None,
    ip: str | None = None,
    epoch_decision: str | None = None,
    expected_state: ExpectedPublishState | None = None,
    publish_publicly: bool = False,
) -> PublishResult:
    if version.game_id != game.id:
        return PublishResult(ok=False, reason="V_VERSION_NOT_IN_GAME", game=game, version=version)
    decision = (epoch_decision or "").strip()
    with transaction.atomic():
        locked = Game.objects.select_for_update().get(pk=game.pk)
        current = GameVersion.objects.select_for_update().get(pk=version.pk)
        if current.game_id != locked.id:
            return PublishResult(
                ok=False, reason="V_VERSION_NOT_IN_GAME", game=locked, version=current
            )
        if not expected_state_matches(locked, expected_state, current):
            return PublishResult(
                ok=False,
                reason=V_PUBLISH_STATE_CHANGED,
                game=locked,
                version=current,
            )
        if locked.current_version_id == current.id:
            # The operation is already complete. Do not append a second
            # publication audit, epoch transition or decision record.
            return PublishResult(
                ok=True,
                reason=ALREADY_CURRENT,
                game=locked,
                version=current,
                previous_epoch=locked.leaderboard_epoch,
                new_epoch=locked.leaderboard_epoch,
            )
        blocked = _mandatory_gates(game=locked, version=current, epoch_decision=decision)
        if blocked is not None:
            return blocked
        catalog_before = getattr(current, "catalog", None)
        if catalog_before is None or not catalog_before.catalog_hash:
            return PublishResult(
                ok=False,
                reason=V_SNAPSHOT_HASH_MISSING,
                game=locked,
                version=current,
            )
        try:
            verify_snapshot_assets(current)
        except MaterializationError as exc:
            return PublishResult(
                ok=False,
                reason=exc.code,
                game=locked,
                version=current,
            )
        candidate = GameVersionCandidate.objects.select_for_update().filter(version=current).first()
        if candidate is not None:
            if candidate.status != GameVersionCandidate.STATUS_READY:
                return PublishResult(
                    ok=False,
                    reason=V_CANDIDATE_NOT_READY,
                    game=locked,
                    version=current,
                )
            if unresolved_conflicts(candidate):
                return PublishResult(
                    ok=False,
                    reason=V_CANDIDATE_CONFLICT_UNRESOLVED,
                    game=locked,
                    version=current,
                )
            current_hash = effective_catalog_hash(locked, current, candidate)
            if (
                not candidate.effective_catalog_hash
                or candidate.effective_catalog_hash != current_hash
            ):
                return PublishResult(
                    ok=False,
                    reason=V_CANDIDATE_OVERRIDE_CHANGED,
                    game=locked,
                    version=current,
                )
        if not force:
            if _validation_blockers(current):
                return PublishResult(
                    ok=False, reason="V_VALIDATION_BLOCKED", game=locked, version=current
                )
            if not autotest_passed(current, now=now):
                return PublishResult(
                    ok=False, reason="V_AUTOTEST_FAILED", game=locked, version=current
                )

        previous_epoch = locked.leaderboard_epoch
        rules_before = current_score_rules(locked)
        rules_after = score_rules(current)
        rules_changed = score_rules_changed(locked, current)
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
                return PublishResult(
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
            promoted_path: Path | None = None
            promoted_existed = False
            try:
                if candidate is not None:
                    if not candidate.private_runtime_path:
                        raise MaterializationError("V_RUNTIME_UNAVAILABLE")
                    promoted_path = artifact_runtime_path(
                        Path(settings.ZIP_PUBLIC_RUNTIME_ROOT),
                        current.runtime_hash,
                        locked.host_label,
                    )
                    promoted_existed = promoted_path.exists()
                    promote_candidate_runtime(candidate, current, locked)
                with transaction.atomic():
                    materialize_version(
                        locked,
                        current,
                        candidate,
                        publish_publicly=publish_publicly,
                    )
            except IntegrityError:
                transaction.set_rollback(True)
                if promoted_path is not None and not promoted_existed:
                    shutil.rmtree(promoted_path, ignore_errors=True)
                return PublishResult(
                    ok=False,
                    reason=V_SLUG_CONFLICT,
                    game=locked,
                    version=current,
                )
            except MaterializationError as exc:
                transaction.set_rollback(True)
                if promoted_path is not None and not promoted_existed:
                    shutil.rmtree(promoted_path, ignore_errors=True)
                return PublishResult(
                    ok=False,
                    reason=exc.code,
                    game=locked,
                    version=current,
                )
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
        if candidate is not None:
            candidate.status = GameVersionCandidate.STATUS_PUBLISHED
            candidate.save(update_fields=["status", "updated_at"])
            from apps.crm.models import AdminAuditLog
            from apps.crm.services.audit import record_audit

            record_audit(
                actor=actor,
                action=AdminAuditLog.ACTION_GAME_CANDIDATE_PUBLISHED,
                object_type="game",
                object_id=locked.id,
                before={
                    "candidate_id": str(candidate.id),
                    "status": GameVersionCandidate.STATUS_READY,
                },
                after={
                    "candidate_id": str(candidate.id),
                    "version_id": str(current.id),
                    "status": candidate.status,
                },
                ip=ip,
            )
        _record_publication(
            action="game.published",
            game=locked,
            version=current,
            before=before,
            actor=actor,
            ip=ip,
            extra_after=extra_after,
        )
    game.refresh_from_db()
    return PublishResult(
        ok=True,
        game=game,
        version=current,
        epoch_decision=decision,
        previous_epoch=previous_epoch,
        new_epoch=locked.leaderboard_epoch,
    )


def schedule_publish(
    game: Game,
    version: GameVersion,
    publish_at: datetime,
) -> PublishResult:
    """Set a future ``publish_at``; mandatory gates are fail-closed here.

    Scheduling cannot ask for a first-version review or an epoch decision, so a
    candidate that needs either is rejected until those decisions are recorded.
    This task does not add or change the Celery scheduling implementation.
    """
    if version.game_id != game.id:
        return PublishResult(ok=False, reason="V_VERSION_NOT_IN_GAME", game=game, version=version)
    decision = ""
    with transaction.atomic():
        locked = Game.objects.select_for_update().get(pk=game.pk)
        current = GameVersion.objects.select_for_update().get(pk=version.pk)
        if current.game_id != locked.id:
            return PublishResult(
                ok=False, reason="V_VERSION_NOT_IN_GAME", game=locked, version=current
            )
        if _validation_blockers(current):
            return PublishResult(
                ok=False, reason="V_VALIDATION_BLOCKED", game=locked, version=current
            )
        if not autotest_passed(current):
            return PublishResult(ok=False, reason="V_AUTOTEST_FAILED", game=locked, version=current)
        blocked = _mandatory_gates(game=locked, version=current, epoch_decision=decision)
        if blocked is not None:
            return blocked
        locked.publish_at = publish_at
        locked.save(update_fields=["publish_at", "updated_at"])
    game.refresh_from_db()
    return PublishResult(ok=True, game=game, version=version)
