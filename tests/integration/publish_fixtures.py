"""Explicit test fixtures for versions that are already manually reviewed."""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import GameVersion


def mark_reviewed(
    version: GameVersion,
    *,
    reviewer: User | None = None,
    reviewed_at: datetime | None = None,
) -> GameVersion:
    """Mark a test-created version as already reviewed through the DB fixture.

    This intentionally uses a direct update so the test does not call the
    production review service; tests that exercise the review workflow must use
    that service instead.
    """
    reviewer = reviewer or User.objects.filter(is_staff=True).first()
    if reviewer is None:
        reviewer = User.objects.create_user(
            login="publish-reviewer",
            password="correct horse battery staple",
            is_staff=True,
        )
    timestamp = reviewed_at or timezone.now()
    GameVersion.objects.filter(
        pk=version.pk,
        manual_review_at__isnull=True,
        manual_review_by__isnull=True,
    ).update(manual_review_by=reviewer, manual_review_at=timestamp)
    version.refresh_from_db()
    return version
