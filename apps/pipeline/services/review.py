"""Mandatory manual review of the first version of a game (§2.14.2, §2.14.5).

The reviewer is always the authenticated staff user supplied by the view; no
identity or timestamp comes from the request body. A review may be recorded
exactly once, together with a complete checklist, and is append-only evidence
on ``GameVersion`` plus ``AdminAuditLog``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import GameVersion

MANUAL_REVIEW_CHECKLIST = (
    ("visual", "Проверены экран запуска, игровой экран и мобильная ширина."),
    ("controls", "Проверены управление, пауза, завершение и повторный запуск."),
    ("security", "Проверены отсутствие внешних запросов и запрещённых API."),
    ("localization", "Проверены заявленные языки и fallback."),
    ("score", "Проверены правила счёта, единицы и границы результата."),
)
MANUAL_REVIEW_KEYS = frozenset(key for key, _label in MANUAL_REVIEW_CHECKLIST)

V_MANUAL_REVIEW_ALREADY_COMPLETE = "V_MANUAL_REVIEW_ALREADY_COMPLETE"
V_MANUAL_REVIEW_CHECKLIST_INCOMPLETE = "V_MANUAL_REVIEW_CHECKLIST_INCOMPLETE"
V_MANUAL_REVIEW_ACTOR_INVALID = "V_MANUAL_REVIEW_ACTOR_INVALID"
V_MANUAL_REVIEW_STATE_INVALID = "V_MANUAL_REVIEW_STATE_INVALID"


@dataclass(slots=True)
class ManualReviewResult:
    ok: bool
    reason: str = ""
    version: GameVersion | None = None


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
        if locked.manual_review_at is not None or locked.manual_review_by_id is not None:
            return ManualReviewResult(
                ok=False,
                reason=(
                    V_MANUAL_REVIEW_ALREADY_COMPLETE
                    if locked.manual_review_complete
                    else V_MANUAL_REVIEW_STATE_INVALID
                ),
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
        from apps.crm.models import AdminAuditLog
        from apps.crm.services.audit import record_audit

        record_audit(
            actor=reviewer,
            action=AdminAuditLog.ACTION_GAME_MANUAL_REVIEWED,
            object_type="game",
            object_id=locked.game_id,
            before={
                "manual_review_by_id": None,
                "manual_review_at": None,
            },
            after={
                "version_id": str(locked.id),
                "manual_review_by_id": str(reviewer.id),
                "manual_review_at": timestamp.isoformat(),
                "checklist": dict.fromkeys(sorted(MANUAL_REVIEW_KEYS), True),
            },
            ip=ip,
        )
    return ManualReviewResult(ok=True, version=locked)


__all__ = [
    "MANUAL_REVIEW_CHECKLIST",
    "MANUAL_REVIEW_KEYS",
    "ManualReviewResult",
    "record_manual_review",
]
