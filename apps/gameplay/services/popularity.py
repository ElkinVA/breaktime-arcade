"""Popularity credit and daily stats (§2.8).

A session completion credits the subject at most once per 30 minutes and
increments the UTC daily counter only when the credit row was actually
updated. Preview/autotest and sub-15s sessions never count.
"""

from __future__ import annotations

from datetime import datetime

from django.db import connection
from django.utils import timezone

from apps.gameplay.models import GameSession

MIN_CREDIT_DURATION_MS = 15_000


def credit_session(
    session: GameSession,
    *,
    duration_ms: int,
    completed: bool,
    now: datetime | None = None,
) -> bool:
    if session.mode not in {GameSession.MODE_USER, GameSession.MODE_GUEST}:
        return False
    if duration_ms < MIN_CREDIT_DURATION_MS:
        return False
    current = now or timezone.now()

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT gameplay_credit_play(%s, %s, %s, %s, %s, %s)",
            [
                session.game_id,
                session.subject_type,
                session.subject_id,
                current,
                duration_ms,
                completed,
            ],
        )
        return bool(cursor.fetchone()[0])
