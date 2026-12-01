"""Explicit test fixtures for versions that are already manually reviewed."""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import GameVersion
from apps.pipeline.services.review import (
    MANUAL_REVIEW_CHECKLIST,
    V_MANUAL_REVIEW_ALREADY_COMPLETE,
    record_manual_review,
)


def mark_reviewed(
    version: GameVersion,
    *,
    reviewer: User | None = None,
    reviewed_at: datetime | None = None,
) -> GameVersion:
    """Mark a test-created version reviewed through the real review service."""
    reviewer = reviewer or User.objects.filter(is_staff=True).first()
    if reviewer is None:
        reviewer, _created = User.objects.get_or_create(
            login="publish-reviewer",
            defaults={"is_staff": True, "is_active": True},
        )
        changed: list[str] = []
        if not reviewer.is_staff:
            reviewer.is_staff = True
            changed.append("is_staff")
        if not reviewer.is_active:
            reviewer.is_active = True
            changed.append("is_active")
        if changed:
            reviewer.save(update_fields=changed)
    result = record_manual_review(
        version,
        reviewer=reviewer,
        checklist={key: True for key, _label in MANUAL_REVIEW_CHECKLIST},
        now=reviewed_at or timezone.now(),
    )
    if not result.ok and result.reason != V_MANUAL_REVIEW_ALREADY_COMPLETE:
        raise AssertionError(f"review fixture rejected: {result.reason}")
    version.refresh_from_db()
    return version
