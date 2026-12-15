"""Submission ordering, idempotency and rollback across the result transaction."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.db import DatabaseError, connection, connections, transaction
from django.test import RequestFactory
from django.utils import timezone
from test_game_results import _game

from apps.accounts.models import User
from apps.gameplay.models import GameResult, GameSession, LeaderboardEntry
from apps.gameplay.models.popularity import GameDailyStats
from apps.gameplay.services.ranking import entry_rank
from apps.gameplay.services.results import submit_result
from apps.gameplay.services.sessions import SessionError, score_rules_snapshot


def _run_for(game, user):
    now = timezone.now()
    return GameSession.objects.create(
        game=game,
        game_version=game.current_version,
        subject_type="user",
        subject_id=user.pk,
        mode="user",
        state="active",
        seed="test",
        activated_at=now - timedelta(seconds=30),
        credited_ms=30_000,
        last_heartbeat_at=now,
        score_rules=score_rules_snapshot(game),
    )


def _submit(user, session, value=50, key="attempt"):
    request = RequestFactory().post("/")
    request.user = user
    return submit_result(request, session.pk, idempotency_key=key, value=value, duration_ms=30_000)


@pytest.mark.django_db
@pytest.mark.parametrize("direction", ["higher_is_better", "lower_is_better"])
def test_equal_score_keeps_first_time_and_exact_rank(direction):
    game = _game(direction=direction)
    a, b = User.objects.bulk_create([User(login="alpha"), User(login="bravo")])
    assert _submit(a, _run_for(game, a))["is_record"]
    assert _submit(b, _run_for(game, b))["rank"] == 2
    best = LeaderboardEntry.objects.get(user=b)
    repeat = _submit(b, _run_for(game, b))
    assert not repeat["is_personal_best"] and repeat["rank"] == 2
    assert LeaderboardEntry.objects.get(user=b).best_result_id == best.best_result_id
    assert entry_rank(game, 1, 50, best.achieved_at, b.pk) == repeat["rank"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same_key", [True, False])
def test_parallel_retries_finish_and_credit_once(same_key):
    game = _game()
    user = User.objects.create(login="parallel")
    session = _run_for(game, user)
    barrier = Barrier(2, timeout=15)

    def worker(key):
        try:
            barrier.wait()
            return _submit(user, session, key=key)
        except SessionError as exc:
            return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(worker, ["one", "one" if same_key else "two"]))
    saved = GameResult.objects.get(session=session)
    assert results.count(saved.response) == (2 if same_key else 1)
    assert results.count("E_SESSION_FINISHED") == int(not same_key)
    assert LeaderboardEntry.objects.get(game=game).best_result_id == saved.pk
    stats = GameDailyStats.objects.get(game=game)
    assert (stats.sessions, stats.completions, stats.unique_sessions) == (1, 1, 1)


@pytest.mark.django_db
@pytest.mark.parametrize("table", ["gameplay_leaderboard_entry", "gameplay_daily_stats"])
def test_failed_result_rolls_back_and_can_be_retried(table):
    game = _game()
    user = User.objects.create(login="retry")
    _submit(user, _run_for(game, user), value=10)
    session = _run_for(game, user)
    with (
        pytest.raises(DatabaseError, match="injected failure"),
        transaction.atomic(),
        connection.cursor() as c,
    ):
        c.execute("""
            CREATE FUNCTION pg_temp.reject_result() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'injected failure'; END;
            $$
        """)
        from psycopg import sql

        c.execute(
            sql.SQL(
                "CREATE TRIGGER reject_write BEFORE INSERT OR UPDATE ON {} "
                "FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_result()"
            ).format(sql.Identifier(table))
        )
        _submit(user, session)
    session.refresh_from_db()
    assert session.state == "active"
    assert GameDailyStats.objects.get(game=game).sessions == 1
    assert not GameResult.objects.filter(session=session).exists()
    assert LeaderboardEntry.objects.get(user=user).value == 10
    assert _submit(user, session)["is_record"]
    assert GameDailyStats.objects.get(game=game).sessions == 2
    assert LeaderboardEntry.objects.get(user=user).value == 50


@pytest.mark.django_db(transaction=True)
def test_result_keeps_its_epoch_while_waiting_for_new_rules():
    from threading import Event

    from apps.catalog.models import Game

    game = _game()
    user = User.objects.create(login="boundary")
    old = _run_for(game, user)
    reading = Event()

    def signal_select(execute, query, params, many, context):
        if "gameplay_session" in query and "FOR UPDATE" in query:
            reading.set()
        return execute(query, params, many, context)

    def finish():
        try:
            with connection.execute_wrapper(signal_select):
                return _submit(user, old, value=90)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            Game.objects.filter(pk=game.pk).update(
                leaderboard_epoch=2, score_max_value=5, score_direction="lower_is_better"
            )
            job = pool.submit(finish)
            assert reading.wait(10)
        assert job.result(timeout=10)["is_record"]
    game.refresh_from_db()
    assert _submit(user, _run_for(game, user), value=3)["is_record"]
    assert dict(LeaderboardEntry.objects.filter(game=game).values_list("epoch", "value")) == {
        1: 90,
        2: 3,
    }


@pytest.mark.django_db(transaction=True)
def test_three_application_queries_without_deferred_model_reads():
    from django.test.utils import CaptureQueriesContext

    game = _game()
    user = User.objects.create(login="readcount")
    session = _run_for(game, user)
    with CaptureQueriesContext(connection) as queries:
        response = _submit(user, session)
    statements = [
        q["sql"] for q in queries.captured_queries if q["sql"].strip().startswith("SELECT")
    ]
    assert len(statements) == 3
    assert "accounts_user" in statements[0] and "FOR SHARE" in statements[0]
    assert (
        "gameplay_session" in statements[1] and "FOR UPDATE OF s FOR SHARE OF g,v" in statements[1]
    )
    assert "gameplay_write_result" in statements[2]
    assert _submit(user, session) == response


@pytest.mark.django_db
@pytest.mark.parametrize(
    "direction,worse,better", [("higher_is_better", 40, 60), ("lower_is_better", 60, 40)]
)
def test_hidden_best_has_no_public_rank_on_non_improving_attempt(direction, worse, better):
    game = _game(direction=direction)
    user = User.objects.create(login="hidden")
    assert _submit(user, _run_for(game, user))["rank"] == 1
    LeaderboardEntry.objects.filter(user=user).update(is_public=False)
    hidden = LeaderboardEntry.objects.get(user=user)
    for score in (worse, hidden.value):
        run = _run_for(game, user)
        reply = _submit(user, run, score)
        assert reply["rank"] is None
        assert not reply["is_personal_best"] and not reply["is_record"]
        assert _submit(user, run, score) == reply
        assert not LeaderboardEntry.objects.filter(user=user, is_public=True).exists()
    improved = _submit(user, _run_for(game, user), better)
    assert improved["rank"] == 1 and improved["is_personal_best"]
    assert LeaderboardEntry.objects.get(user=user, is_public=True).value == better


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same_user", [True, False])
def test_distinct_runs_verify_concurrently_and_rank_consistently(monkeypatch, same_user):
    from apps.gameplay.services import results

    game = _game()
    first = User.objects.create(login="first")
    second = first if same_user else User.objects.create(login="second")
    sessions = [_run_for(game, first), _run_for(game, second)]
    verify = results.verify
    barrier = Barrier(2, timeout=10)

    def synchronize(*args, **kwargs):
        barrier.wait()
        return verify(*args, **kwargs)

    def finish(i):
        try:
            return _submit((first, second)[i], sessions[i], value=10 + i)
        finally:
            connections.close_all()

    monkeypatch.setattr(results, "verify", synchronize)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(finish, [0, 1]))
    assert replies[1]["rank"] == 1
    assert LeaderboardEntry.objects.get(user=second).value == 11
    assert LeaderboardEntry.objects.count() == (1 if same_user else 2)
    stats = GameDailyStats.objects.get(game=game)
    assert (stats.sessions, stats.completions, stats.unique_sessions) == (
        2,
        2,
        1 if same_user else 2,
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same_key", [True, False])
def test_retry_waiting_on_session_observes_previously_uncommitted_response(same_key):
    import time
    from queue import Queue

    game = _game()
    user = User.objects.create(login="waiter")
    session = _run_for(game, user)
    pid = Queue()

    def retry():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                pid.put(cursor.fetchone()[0])
            return _submit(user, session, key="attempt" if same_key else "another")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic(), connection.cursor() as cursor:
            saved = _submit(user, session)
            job = pool.submit(retry)
            waiter = pid.get(timeout=10)
            deadline = time.monotonic() + 10
            while True:
                cursor.execute("SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))", [waiter])
                if cursor.fetchone()[0]:
                    break
                assert time.monotonic() < deadline
                time.sleep(0.01)
        if same_key:
            assert job.result(timeout=10) == saved
        else:
            with pytest.raises(SessionError) as error:
                job.result(timeout=10)
            assert (error.value.code, error.value.status) == ("E_SESSION_FINISHED", 410)
    assert GameDailyStats.objects.get(game=game).sessions == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("idle", [True, False])
def test_result_expires_stale_run_once_without_awarding_score(idle):
    game = _game()
    user = User.objects.create(login="timeout")
    session = _run_for(game, user)
    session.activated_at = timezone.now() - timedelta(minutes=35)
    session.max_session_seconds = 3600 if idle else 600
    if idle:
        session.last_heartbeat_at = session.activated_at
    session.save()

    for _ in range(2):
        with pytest.raises(SessionError) as error:
            _submit(user, session)
        assert (error.value.code, error.value.status) == ("E_SESSION_EXPIRED", 410)
        session.refresh_from_db()
        assert session.state == GameSession.STATE_EXPIRED
        assert not GameResult.objects.filter(session=session).exists()
        assert not LeaderboardEntry.objects.filter(game=game).exists()
        stats = GameDailyStats.objects.get(game=game)
        assert (stats.sessions, stats.completions, stats.avg_duration_ms) == (1, 0, 30_000)
