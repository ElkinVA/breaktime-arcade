"""CRM step-up validity at wall-clock boundaries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from django.contrib.sessions.backends.db import SessionStore

from apps.crm.services.step_up import (
    SESSION_KEY,
    STEP_UP_CLOCK_SKEW_SECONDS,
    is_step_up_valid,
    step_up_ttl_seconds,
)

STAMP = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def _session(stamp: datetime = STAMP) -> SessionStore:
    session = SessionStore()
    session[SESSION_KEY] = stamp.isoformat()
    return session


def test_step_up_tolerates_small_backward_clock_step() -> None:
    """A correction just after elevation must not reject the fresh step-up."""
    skew = timedelta(seconds=STEP_UP_CLOCK_SKEW_SECONDS)

    assert is_step_up_valid(_session(), now=STAMP - skew)
    assert not is_step_up_valid(_session(), now=STAMP - skew - timedelta(seconds=1))


def test_step_up_still_honours_the_configured_ttl() -> None:
    ttl = timedelta(seconds=step_up_ttl_seconds())

    assert is_step_up_valid(_session(), now=STAMP + ttl)
    assert not is_step_up_valid(_session(), now=STAMP + ttl + timedelta(seconds=1))


def test_step_up_rejects_missing_or_invalid_timestamp() -> None:
    assert not is_step_up_valid(SessionStore(), now=STAMP)

    session = SessionStore()
    session[SESSION_KEY] = "not-a-date"
    assert not is_step_up_valid(session, now=STAMP)
