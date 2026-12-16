"""Offline corruption cases for the same-player result drill."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Row

import pytest

from .fixture import verify_burst


@pytest.fixture
def burst():
    start = datetime(2026, 1, 1, 23, 59, 59, tzinfo=UTC)
    end = start + timedelta(seconds=1)
    entries, results, board, credits = [], [], [], []
    for value in range(1, 401):
        player = min(value, 301)
        moment = start if value <= 350 else end
        entry = Row(pk=value, game_id=1, game_version_id=2, subject_id=player, finished_at=moment)
        entries.append(entry)
        # Score 400 commits before all other attempts by this player.
        best = value <= 300 or value == 400
        results.append(
            Row(
                pk=1000 + value,
                session=entry,
                session_id=value,
                value=value,
                game_id=1,
                game_version_id=2,
                user_id=player,
                subject_type="user",
                idempotency_key=f"drill-{value - 1}" if value <= 300 else f"burst-{value - 301}",
                is_public=True,
                is_test=False,
                is_quarantined=False,
                epoch=1,
                response={
                    "status": "saved",
                    "rank": 1,
                    "is_personal_best": best,
                    "is_record": best,
                },
            )
        )
        if best:
            board.append(
                Row(
                    game_id=1,
                    user_id=player,
                    value=value,
                    best_result_id=1000 + value,
                    epoch=1,
                    is_public=True,
                )
            )
            credits.append(
                Row(game_id=1, subject_id=player, subject_type="user", last_credited_at=moment)
            )
    daily = [
        Row(
            game_id=1,
            date=start.date(),
            sessions=350,
            completions=350,
            unique_sessions=300,
            avg_duration_ms=30000,
        ),
        Row(
            game_id=1,
            date=end.date(),
            sessions=50,
            completions=50,
            unique_sessions=1,
            avg_duration_ms=30000,
        ),
    ]
    return entries, results, board, credits, daily


def test_burst_crosses_midnight_and_best_can_commit_first(burst):
    assert verify_burst(1, *burst) == {
        "verified_bests": 301,
        "verified_credits": 301,
        "verified_completions": 400,
    }


@pytest.mark.parametrize(
    ("table", "field", "bad"),
    [
        (1, "user_id", 1),
        (1, "session_id", 399),
        (1, "idempotency_key", "burst-0"),
        (1, "is_quarantined", True),
        (1, "game_version_id", 3),
        (2, "best_result_id", 1399),
        (2, "is_public", False),
        (2, "epoch", 2),
        (3, "subject_id", 1),
        (3, "game_id", 2),
        (4, "unique_sessions", 100),
        (4, "completions", 49),
        (4, "avg_duration_ms", 0),
    ],
)
def test_burst_detects_corruption_with_unchanged_counts(burst, table, field, bad):
    setattr(burst[table][-1], field, bad)
    with pytest.raises(AssertionError):
        verify_burst(1, *burst)


@pytest.mark.parametrize(
    "change",
    [
        {"rank": 2},
        {"rank": True},
        {"is_record": False},
        {"is_personal_best": False},
        {"status": "quarantined"},
    ],
)
def test_burst_detects_corrupt_winner_response(burst, change):
    burst[1][-1].response.update(change)
    with pytest.raises(AssertionError):
        verify_burst(1, *burst)
