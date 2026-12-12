"""Development-only fixture for the mandatory first-version manual review.

The review gate itself stays mandatory: this helper records a real review
through :func:`record_manual_review` for disposable development games built by
the dev seed command and the browser-E2E Live Room fixture. It refuses to run
unless ``DEBUG`` is enabled, so it cannot be used to create reviewers or
reviews in staging or production. Production publication services never call
this module.
"""

from __future__ import annotations

from django.conf import settings

from apps.accounts.models import User
from apps.catalog.models import GameVersion
from apps.pipeline.services.review import (
    MANUAL_REVIEW_CHECKLIST,
    ManualReviewResult,
    record_manual_review,
)

DEV_REVIEWER_LOGIN = "dev-seed-reviewer"


def ensure_dev_reviewer() -> User:
    """Return the shared development reviewer with an unusable password."""
    if not settings.DEBUG:
        raise RuntimeError("development reviewer is only available with DEBUG=True")
    reviewer, _created = User.objects.get_or_create(
        login=DEV_REVIEWER_LOGIN,
        defaults={"is_staff": True, "is_active": True},
    )
    changed: list[str] = []
    if not reviewer.is_staff:
        reviewer.is_staff = True
        changed.append("is_staff")
    if not reviewer.is_active:
        reviewer.is_active = True
        changed.append("is_active")
    if reviewer.has_usable_password():
        reviewer.set_unusable_password()
        changed.append("password")
    if changed:
        reviewer.save(update_fields=changed)
    return reviewer


def record_dev_review(version: GameVersion) -> ManualReviewResult:
    """Record a complete review for a disposable development version."""
    if not settings.DEBUG:
        raise RuntimeError("development review is only available with DEBUG=True")
    reviewer = ensure_dev_reviewer()
    return record_manual_review(
        version,
        reviewer=reviewer,
        checklist={key: True for key, _label in MANUAL_REVIEW_CHECKLIST},
    )


__all__ = ["DEV_REVIEWER_LOGIN", "ensure_dev_reviewer", "record_dev_review"]
