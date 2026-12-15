"""Service-level S3 diagnostic on pytest's disposable database.

BA_RESULT_LOAD=1 pytest -s -m load tests/integration/test_result_load.py

Report latency from scheduled submission, including executor queueing. This
does not measure HTTP, throttling or end-to-end production capacity.
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.db import connections
from django.test import RequestFactory
from django.utils import timezone
from test_game_results import _game

from apps.accounts.models import User
from apps.gameplay.models import GameResult, GameSession, LeaderboardEntry
from apps.gameplay.services.results import submit_result
from apps.gameplay.services.sessions import score_rules_snapshot

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.load,
    pytest.mark.skipif(os.getenv("BA_RESULT_LOAD") != "1", reason="Opt in with BA_RESULT_LOAD=1"),
]


@pytest.mark.parametrize("burst", [False, True], ids=["60-per-second", "same-user-burst"])
def test_result_load(burst: bool) -> None:
    game = _game()
    count = 100 if burst else 300
    users = User.objects.bulk_create(
        [User(login=f"load{n}", password="!") for n in range(1 if burst else count)]
    )
    now = timezone.now()
    sessions = GameSession.objects.bulk_create(
        [
            GameSession(
                game=game,
                score_rules=score_rules_snapshot(game),
                game_version=game.current_version,
                subject_type=GameSession.SUBJECT_USER,
                subject_id=users[i % len(users)].pk,
                mode=GameSession.MODE_USER,
                state=GameSession.STATE_ACTIVE,
                seed=f"seed-{i}",
                max_session_seconds=1800,
                credited_ms=30_000,
                activated_at=now - timedelta(seconds=30),
                last_heartbeat_at=now,
            )
            for i in range(count)
        ]
    )
    # Start the whole burst together, even on hosts with few CPU cores.
    barrier = Barrier(count, timeout=45) if burst else None

    def worker(index: int, scheduled: float) -> float:
        request = RequestFactory().post("/")
        request.user = users[index % len(users)]
        try:
            if barrier is not None:
                barrier.wait()
                scheduled = time.monotonic()
            reply = submit_result(
                request,
                sessions[index].pk,
                idempotency_key=f"result-{index}",
                value=index,
                duration_ms=30_000,
            )
            assert reply["status"] == "saved"
            return (time.monotonic() - scheduled) * 1000
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=count if burst else 32) as executor:
        start = time.monotonic()
        jobs = []
        for index in range(count):
            target = start if burst else start + index / 60
            if not burst:
                time.sleep(max(0, target - time.monotonic()))
            jobs.append(executor.submit(worker, index, target))
        durations = sorted(job.result() for job in jobs)
    p95 = durations[count * 95 // 100 - 1]
    print(  # noqa: T201 - explicit load test output
        f"burst={burst} n={count} p95_ms={p95:.1f} max_ms={durations[-1]:.1f}"
    )
    assert GameResult.objects.filter(game=game).count() == count
    assert GameSession.objects.filter(game=game, state=GameSession.STATE_FINISHED).count() == count
    board = LeaderboardEntry.objects.filter(game=game)
    assert board.count() == len(users)
    assert dict(board.values_list("user_id", "value")) == {
        users[i % len(users)].pk: i for i in range(count)
    }
