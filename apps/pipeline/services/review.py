"""Mandatory manual review of the first version of a game (§2.14.2, §2.14.5).

The reviewer is always the authenticated staff user supplied by the view; no
identity or timestamp comes from the request body. A review may be recorded
exactly once, together with a complete checklist, and is append-only evidence
on ``GameVersion`` plus ``AdminAuditLog``.

Publication does not trust the two denormalized ``GameVersion`` fields alone.
The authoritative proof is the immutable ``game.manual_reviewed`` audit event:
game, version, reviewer, timestamp and the complete checklist must all agree.
This keeps the historical review valid after the reviewer account is deleted
or deactivated, while any fields-without-audit mutation stays fail-closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import GameVersion

if TYPE_CHECKING:
    from collections.abc import Iterable

    from apps.crm.models import AdminAuditLog

MANUAL_REVIEW_CHECKLIST = (
    ("visual", "Проверены экран запуска, игровой экран и мобильная ширина."),
    ("controls", "Проверены управление, пауза, завершение и повторный запуск."),
    ("security", "Проверены отсутствие внешних запросов и запрещённых API."),
    ("localization", "Проверены заявленные языки и fallback."),
    ("score", "Проверены правила счёта, единицы и границы результата."),
)
MANUAL_REVIEW_KEYS = frozenset(key for key, _label in MANUAL_REVIEW_CHECKLIST)
MANUAL_REVIEW_ACTION = "game.manual_reviewed"

V_MANUAL_REVIEW_ALREADY_COMPLETE = "V_MANUAL_REVIEW_ALREADY_COMPLETE"
V_MANUAL_REVIEW_CHECKLIST_INCOMPLETE = "V_MANUAL_REVIEW_CHECKLIST_INCOMPLETE"
V_MANUAL_REVIEW_ACTOR_INVALID = "V_MANUAL_REVIEW_ACTOR_INVALID"
V_MANUAL_REVIEW_STATE_INVALID = "V_MANUAL_REVIEW_STATE_INVALID"
V_MANUAL_REVIEW_EVIDENCE_INVALID = "V_MANUAL_REVIEW_EVIDENCE_INVALID"


@dataclass(frozen=True, slots=True)
class ManualReviewEvidence:
    """Validated immutable proof of one manual review."""

    version_id: UUID
    game_id: UUID
    reviewer_id: UUID
    reviewed_at: datetime
    checklist: dict[str, bool]
    reviewer_label: str
    audit_id: int


@dataclass(frozen=True, slots=True)
class ManualReviewInspection:
    """Review evidence plus enough state for UI/projection decisions."""

    evidence: ManualReviewEvidence | None
    has_events: bool
    fields_present: bool

    @property
    def invalid(self) -> bool:
        """True when stored fields exist without valid, unambiguous evidence."""
        return self.evidence is None and (self.has_events or self.fields_present)


@dataclass(slots=True)
class ManualReviewResult:
    ok: bool
    reason: str = ""
    version: GameVersion | None = None


def _as_aware(value: datetime) -> datetime:
    if timezone.is_naive(value):
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_reviewed_at(value: object) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None
    return _as_aware(parsed)


def _review_events(game_id: UUID) -> list[AdminAuditLog]:
    """Load review audit rows for one game; callers validate them in Python."""
    from apps.crm.models import AdminAuditLog

    return list(
        AdminAuditLog.objects.filter(
            action=MANUAL_REVIEW_ACTION,
            object_type="game",
            object_id=game_id,
        )
        .only(
            "id",
            "actor_id",
            "action",
            "object_type",
            "object_id",
            "before_data",
            "after_data",
        )
        .order_by("id")
    )


def _associated_events(
    version: GameVersion,
    events: Iterable[AdminAuditLog],
) -> list[AdminAuditLog]:
    version_id = str(version.id)
    return [
        event
        for event in events
        if isinstance(event.after_data, dict)
        and str(event.after_data.get("version_id") or "") == version_id
    ]


def _evidence_from_event(
    version: GameVersion,
    event: AdminAuditLog,
) -> ManualReviewEvidence | None:
    """Return evidence only when every immutable review dimension agrees."""
    after = event.after_data if isinstance(event.after_data, dict) else None
    before = event.before_data if isinstance(event.before_data, dict) else None
    if after is None or before is None:
        return None
    if event.action != MANUAL_REVIEW_ACTION:
        return None
    if event.object_type != "game" or str(event.object_id) != str(version.game_id):
        return None
    if str(after.get("version_id") or "") != str(version.id):
        return None
    if before != {"manual_review_by_id": None, "manual_review_at": None}:
        return None

    raw_reviewer = after.get("manual_review_by_id")
    if not isinstance(raw_reviewer, str) or not raw_reviewer:
        return None
    try:
        reviewer_id = UUID(raw_reviewer)
    except ValueError, AttributeError, TypeError:
        return None

    reviewed_at = _parse_reviewed_at(after.get("manual_review_at"))
    if reviewed_at is None or version.manual_review_at is None:
        return None
    if _as_aware(version.manual_review_at) != reviewed_at:
        return None

    checklist = after.get("checklist")
    if not isinstance(checklist, dict):
        return None
    if set(checklist) != MANUAL_REVIEW_KEYS:
        return None
    if not all(value is True for value in checklist.values()):
        return None

    version_reviewer_id = (
        str(version.manual_review_by_id) if version.manual_review_by_id is not None else None
    )
    event_actor_id = str(event.actor_id) if event.actor_id is not None else None
    reviewer_text = str(reviewer_id)
    if version_reviewer_id is not None and version_reviewer_id != reviewer_text:
        return None
    if event_actor_id is not None and event_actor_id != reviewer_text:
        return None
    # A NULL version reviewer is legitimate only when the actor was deleted at
    # the same time. An independent clear/reassign is not valid evidence.
    if (version_reviewer_id is None) != (event_actor_id is None):
        return None

    raw_login = after.get("manual_review_by_login")
    if isinstance(raw_login, str) and raw_login:
        reviewer_label = raw_login
    elif version_reviewer_id is None:
        reviewer_label = f"удалённый сотрудник ({reviewer_text})"
    else:
        reviewer_label = reviewer_text

    return ManualReviewEvidence(
        version_id=version.id,
        game_id=version.game_id,
        reviewer_id=reviewer_id,
        reviewed_at=reviewed_at,
        checklist=dict(checklist),
        reviewer_label=reviewer_label,
        audit_id=event.id,
    )


def inspect_manual_review(
    version: GameVersion,
    *,
    events: Iterable[AdminAuditLog] | None = None,
) -> ManualReviewInspection:
    """Inspect review evidence without trusting denormalized fields alone."""
    if events is None:
        events = _review_events(version.game_id)
    associated = _associated_events(version, events)
    fields_present = version.manual_review_by_id is not None or version.manual_review_at is not None
    if not associated:
        return ManualReviewInspection(
            evidence=None,
            has_events=False,
            fields_present=fields_present,
        )
    if len(associated) != 1:
        return ManualReviewInspection(
            evidence=None,
            has_events=True,
            fields_present=fields_present,
        )
    return ManualReviewInspection(
        evidence=_evidence_from_event(version, associated[0]),
        has_events=True,
        fields_present=fields_present,
    )


def manual_review_inspection_map(
    game_id: UUID,
    versions: Iterable[GameVersion],
) -> dict[UUID, ManualReviewInspection]:
    """Inspect all versions of one game with a single audit query."""
    versions = tuple(versions)
    if not versions:
        return {}
    events = _review_events(game_id)
    return {version.id: inspect_manual_review(version, events=events) for version in versions}


def record_manual_review(
    version: GameVersion,
    *,
    reviewer: User | None,
    checklist: dict[str, Any] | None,
    now: datetime | None = None,
    ip: str | None = None,
) -> ManualReviewResult:
    """Record the one-time review; a second attempt is always rejected."""
    if (
        reviewer is None
        or not reviewer.is_authenticated
        or not reviewer.is_staff
        or not reviewer.is_active
    ):
        return ManualReviewResult(ok=False, reason=V_MANUAL_REVIEW_ACTOR_INVALID, version=version)
    submitted = checklist if isinstance(checklist, dict) else {}
    if set(submitted) != MANUAL_REVIEW_KEYS or not all(
        submitted.get(key) is True for key in MANUAL_REVIEW_KEYS
    ):
        return ManualReviewResult(
            ok=False,
            reason=V_MANUAL_REVIEW_CHECKLIST_INCOMPLETE,
            version=version,
        )

    timestamp = now or timezone.now()
    with transaction.atomic():
        locked = GameVersion.objects.select_for_update().get(pk=version.pk)
        inspection = inspect_manual_review(locked)
        if inspection.evidence is not None:
            return ManualReviewResult(
                ok=False,
                reason=V_MANUAL_REVIEW_ALREADY_COMPLETE,
                version=locked,
            )
        if inspection.has_events or inspection.fields_present:
            return ManualReviewResult(
                ok=False,
                reason=V_MANUAL_REVIEW_STATE_INVALID,
                version=locked,
            )
        locked.manual_review_by = reviewer
        locked.manual_review_at = timestamp
        try:
            locked.save(update_fields=["manual_review_by", "manual_review_at"])
        except ValidationError:
            return ManualReviewResult(
                ok=False,
                reason=V_MANUAL_REVIEW_STATE_INVALID,
                version=locked,
            )
        from apps.crm.services.audit import record_audit

        record_audit(
            actor=reviewer,
            action=MANUAL_REVIEW_ACTION,
            object_type="game",
            object_id=locked.game_id,
            before={
                "manual_review_by_id": None,
                "manual_review_at": None,
            },
            after={
                "version_id": str(locked.id),
                "manual_review_by_id": str(reviewer.id),
                "manual_review_by_login": reviewer.login,
                "manual_review_at": timestamp.isoformat(),
                "checklist": dict.fromkeys(sorted(MANUAL_REVIEW_KEYS), True),
            },
            ip=ip,
        )
    return ManualReviewResult(ok=True, version=locked)


__all__ = [
    "MANUAL_REVIEW_ACTION",
    "MANUAL_REVIEW_CHECKLIST",
    "MANUAL_REVIEW_KEYS",
    "ManualReviewEvidence",
    "ManualReviewInspection",
    "ManualReviewResult",
    "V_MANUAL_REVIEW_EVIDENCE_INVALID",
    "inspect_manual_review",
    "manual_review_inspection_map",
    "record_manual_review",
]
