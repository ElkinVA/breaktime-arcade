from datetime import UTC, datetime, timedelta

import pytest
from django.conf import settings


@pytest.mark.parametrize(
    ("name", "previous", "due"),
    [
        ("backup-full-daily", "2026-02-28 03:00", "2026-03-01 03:00"),
        ("restore-check-monthly", "2026-02-01 04:00", "2026-03-01 04:00"),
        ("restore-check-monthly", "2026-12-01 04:00", "2027-01-01 04:00"),
    ],
)
def test_backup_calendar(monkeypatch, name, previous, due):
    assert settings.CELERY_TIMEZONE == "UTC"
    schedule = settings.CELERY_BEAT_SCHEDULE[name]["schedule"]
    last = datetime.fromisoformat(previous).replace(tzinfo=UTC)
    slot = datetime.fromisoformat(due).replace(tzinfo=UTC)
    now = slot - timedelta(seconds=1)
    monkeypatch.setattr(schedule, "nowfun", lambda: now)
    assert not schedule.is_due(last).is_due
    now = slot
    assert schedule.is_due(last).is_due
    now = slot + timedelta(minutes=8)
    assert schedule.is_due(last).is_due
    assert not schedule.is_due(slot).is_due
