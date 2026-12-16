"""Isolated Docker fixture. Its stdout is a private control pipe, never a log."""

from __future__ import annotations

# Fixed English fixture, independent of any deployed catalog or editorial data.
TAG_NAMES = {
    "local-multiplayer": "One device",
    "online-multiplayer": "Online with friends",
    "words": "Word games",
    "deduction": "Social deduction",
    "party": "Party games",
    "social": "Conversation",
    "endless": "Endless mode",
    "neon": "Neon",
    "reflex": "Reflexes",
    "skill": "Skill",
}


def seed_catalog_terms(games):
    from apps.catalog.models import GenreTranslation, Tag, TagTranslation
    from apps.i18n.models import Language

    languages = list(Language.objects.filter(code__in=["en", "es", "fr", "de", "nl", "ru"]))
    assert len(languages) == 6
    tags = {code: Tag.objects.create(code=code, needs_translation=False) for code in TAG_NAMES}
    TagTranslation.objects.bulk_create(
        [
            TagTranslation(
                tag=tags[code],
                language=language,
                slug=code,
                name=name if language.code == "en" else f"{language.code} {name}",
            )
            for code, name in TAG_NAMES.items()
            for language in languages
        ]
    )
    assert TagTranslation.objects.count() == 60
    shared = ("deduction", "party", "social", "words")
    groups = [
        ("skill", "neon", "reflex", "endless"),
        (*shared, "local-multiplayer"),
        (*shared, "online-multiplayer"),
    ]
    english = next(lang for lang in languages if lang.code == "en")
    for i, (game, codes) in enumerate(zip(games, groups, strict=True)):
        game.tags.add(*(tags[code] for code in codes))
        GenreTranslation.objects.create(
            genre=game.primary_genre, language=english, name=f"Genre {i}", slug=f"filter-{i}"
        )


def verify_burst(game_id, entries, results, board, credits, daily):
    """Check persisted identities and totals without assuming commit order."""
    from collections import Counter
    from datetime import UTC

    assert len(entries) == len(results) == 400
    expected = {}
    finishes = Counter()
    submissions = set()
    for value, (entry, result) in enumerate(zip(entries, results, strict=True), 1):
        assert result.game_id == entry.game_id == game_id
        assert result.game_version_id == entry.game_version_id
        assert result.session_id == entry.pk and result.value == value
        assert result.user_id == entry.subject_id and result.subject_type == "user"
        assert result.idempotency_key == (
            f"drill-{value - 1}" if value <= 300 else f"burst-{value - 301}"
        )
        assert result.is_public and not result.is_test and not result.is_quarantined
        reply = result.response
        assert reply["status"] == "saved"
        rank = reply["rank"]
        assert type(rank) is int and 1 <= rank <= 301
        assert type(reply["is_personal_best"]) is bool
        if value <= 300 or value == 400:
            assert reply["is_personal_best"] is True
        # The burst player always leads, even if a better attempt committed first.
        if value > 300:
            assert rank == 1
        assert reply["is_record"] is (reply["is_personal_best"] and rank == 1)
        expected[result.user_id] = (result.value, result.pk, result.epoch)
        submissions.add((result.user_id, result.session.finished_at))
        finishes[result.session.finished_at.astimezone(UTC).date()] += 1

    assert len(board) == len(expected) == len(credits) == 301
    assert {
        row.user_id: (row.value, row.best_result_id, row.epoch)
        for row in board
        if row.game_id == game_id and row.is_public
    } == expected
    assert {
        c.subject_id for c in credits if c.game_id == game_id and c.subject_type == "user"
    } == set(expected)
    # A run can cross UTC midnight. The first credited submission need not have
    # the earliest timestamp among concurrent attempts.
    assert all((c.subject_id, c.last_credited_at) in submissions for c in credits)
    unique = Counter(c.last_credited_at.astimezone(UTC).date() for c in credits)
    assert len(daily) == len(finishes)
    assert {
        row.date: (row.sessions, row.completions, row.unique_sessions, row.avg_duration_ms)
        for row in daily
        if row.game_id == game_id
    } == {day: (count, count, unique[day], 30000) for day, count in finishes.items()}
    assert sum(row.unique_sessions for row in daily) == 301
    return {
        "verified_bests": len(board),
        "verified_credits": len(credits),
        "verified_completions": sum(row.completions for row in daily),
    }


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")

    import django

    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection

    assert settings.DATABASES["default"]["HOST"] == "127.0.0.1"
    assert settings.DATABASES["default"]["NAME"] == "rank_drill"
    pool_config = settings.DATABASES["default"]["OPTIONS"]["pool"]
    assert pool_config["min_size"] == 2 and pool_config["max_size"] in (2, 3, 4)
    assert connection.introspection.table_names() == []
    call_command("migrate", interactive=False, verbosity=0)
    import os
    import time
    from datetime import timedelta

    from django.utils import timezone

    from apps.accounts.models import User
    from apps.catalog.models import Game, GameVersion, Genre
    from apps.gameplay.models import GameResult, GameSession, LeaderboardEntry
    from apps.gameplay.services.sessions import score_rules_snapshot

    def _game(
        *,
        technical_id: str = "result_game",
        direction: str = "higher_is_better",
        verification: dict[str, object] | None = None,
    ) -> Game:
        genre = Genre.objects.create(code=f"genre_{technical_id}")
        game = Game.objects.create(
            technical_id=technical_id,
            host_label=f"{technical_id.replace('_', '-')}.games.test",
            slug=f"slug-{technical_id}",
            primary_genre=genre,
            status=Game.STATUS_PUBLISHED,
            published_at=timezone.now(),
            max_session_seconds=1800,
            score_direction=direction,
        )
        version = GameVersion.objects.create(
            game=game,
            semver="1.0.0",
            package_hash="a" * 64,
            runtime_hash="b" * 64,
            sdk_version="1.1.0",
            size_bytes=1000,
            manifest={"verification": verification} if verification else {},
            supported_languages=["en"],
        )
        game.current_version = version
        game.save(update_fields=["current_version"])
        return game

    def run() -> None:
        game = _game(technical_id="different_users")
        count = 300
        users = User.objects.bulk_create(
            [User(login=f"load{n}", password="!") for n in range(count)]
        )
        from apps.catalog.models import GameTranslation
        from apps.i18n.models import Language

        language = Language.objects.get(code="en")
        games = [game, _game(technical_id="second"), _game(technical_id="third")]
        if os.environ["CATALOG_TERMS"] == "1":
            seed_catalog_terms(games)
        for k, g in enumerate(games):
            GameTranslation.objects.create(
                game=g,
                language=language,
                name=f"Drill {k}",
                slug=f"drill-{k}",
                short_description="preview",
                description="summary",
            )
        import json
        import subprocess
        from http.client import HTTPConnection

        from django.middleware.csrf import _get_new_csrf_string
        from django.test import Client

        headers = []
        for i, user in enumerate(users):
            client = Client()
            client.force_login(user)
            token = _get_new_csrf_string()
            headers.append(
                {
                    "Host": "portal.test:8443",
                    "Origin": "https://portal.test:8443",
                    "X-Forwarded-Proto": "https",
                    "Content-Type": "application/json",
                    "Idempotency-Key": f"drill-{i}",
                    "X-CSRFToken": token,
                    "Cookie": f"sessionid={client.cookies['sessionid'].value}; csrftoken={token}",
                }
            )
        connection.close()
        connection.close_pool()

        import redis

        broker = redis.Redis.from_url(settings.CELERY_BROKER_URL)
        assert broker.ping()

        def depth():
            return sum(broker.llen(k) for k in broker.scan_iter() if broker.type(k) == b"list")

        worker = subprocess.Popen(
            [
                "/opt/venv/bin/celery",
                "-A",
                "config",
                "worker",
                "-Q",
                "default,celery",
                "-P",
                "solo",
                "--without-gossip",
                "--without-mingle",
                "--loglevel=ERROR",
            ],
            stdout=subprocess.DEVNULL,
        )
        from config import celery_app

        def check_worker():
            assert any(
                worker.poll() is None and celery_app.control.ping(timeout=2) for _ in range(6)
            )

        target = ["config.wsgi:application"]
        gunicorn_env = os.environ.copy()
        if source := os.environ.pop("DRILL_WSGI", ""):
            from pathlib import Path
            from tempfile import mkdtemp

            # This directory lives only inside the disposable app container.
            directory = Path(mkdtemp(prefix="drill-"))
            (directory / "drill_wsgi.py").write_text(source)
            # Gunicorn resolves its worker class before loading the WSGI app.
            gunicorn_env["PYTHONPATH"] = str(directory)
            target = ["--worker-class", "drill_wsgi.TimedWorker", "drill_wsgi:create_app()"]
        proc = subprocess.Popen(  # noqa: S603 - fixed Gunicorn targets and private temp path
            [
                "/opt/venv/bin/gunicorn",
                *target,
                "--bind",
                "127.0.0.1:8000",
                "--workers",
                "4",
                "--threads",
                "2",
                "--timeout",
                "60",
                "--no-control-socket",
                "--log-level",
                "error",
            ],
            env=gunicorn_env,
        )
        try:
            for _ in range(40):
                try:
                    c = HTTPConnection("127.0.0.1", 8000, timeout=35)
                    c.request("GET", "/healthz", headers={"X-Forwarded-Proto": "https"})
                    r = c.getresponse()
                    r.read()
                    c.close()
                    if r.status == 200:
                        break
                except ConnectionError:
                    pass
                time.sleep(0.3)
            else:
                raise RuntimeError("health")
            time.sleep(1)
            check_worker()
            duration = int(os.environ["MINUTES"]) * 60
            scenario = os.environ["SCENARIO"]
            assert scenario in {"s1", "s2", "s3", "s4"}
            now = timezone.now()

            subjects = users if scenario == "s4" else []
            if scenario == "s3":
                special = User.objects.create(login="simultaneous", password="!")
                subjects = users + [special] * 100
            entries = GameSession.objects.bulk_create(
                [
                    GameSession(
                        game=game,
                        score_rules=score_rules_snapshot(game),
                        game_version=game.current_version,
                        subject_type="user",
                        subject_id=subject.pk,
                        mode="user",
                        state="active",
                        seed=f"seed-{i}",
                        max_session_seconds=1800,
                        credited_ms=30000 if scenario == "s3" or i < 150 else 0,
                        activated_at=now
                        - timedelta(seconds=30 if scenario == "s3" else 60 - i / 5),
                        last_heartbeat_at=now
                        if scenario == "s3"
                        else now - timedelta(seconds=30 - (i % 150) / 5),
                    )
                    for i, subject in enumerate(subjects)
                ]
            )
            ids = [str(entry.pk) for entry in entries[:300]] if entries else [None] * 300
            connection.close()
            connection.close_pool()
            import select
            import sys
            from pathlib import Path

            def cpu():
                return {
                    k: int(v)
                    for k, v in (
                        line.split()
                        for line in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines()
                    )
                }

            assert depth() == 0
            extra = {}
            if scenario == "s3":
                from concurrent.futures import ThreadPoolExecutor
                from threading import Barrier

                from django.db import connections
                from django.test import RequestFactory

                from apps.gameplay.services.results import submit_result

                barrier = Barrier(101, timeout=40)

                def score(i):
                    request = RequestFactory().post("/")
                    request.user = special
                    try:
                        barrier.wait()
                        start = time.perf_counter()
                        reply = submit_result(
                            request,
                            entries[i + 300].pk,
                            idempotency_key=f"burst-{i}",
                            value=301 + i,
                            duration_ms=30000,
                        )
                        assert reply["status"] == "saved"
                        return (time.perf_counter() - start) * 1000
                    finally:
                        connections.close_all()

                pool = ThreadPoolExecutor(max_workers=100)
                spikes = [pool.submit(score, i) for i in range(100)]
                while barrier.n_waiting != 100 and not barrier.broken:
                    time.sleep(0.005)
                assert not barrier.broken
            prev = cpu()
            sys.stdout.write(
                json.dumps({"headers": headers, "ids": ids, "cert": os.environ["TEST_TLS_CERT"]})
                + "\n"
            )
            deadline = time.monotonic() + duration + 90
            next_sample = time.monotonic() + 60
            while True:
                assert time.monotonic() < deadline
                if select.select([sys.stdin], [], [], max(0, next_sample - time.monotonic()))[0]:
                    signal = sys.stdin.readline().strip()
                    if scenario == "s3" and signal == "BURST" and not extra:
                        barrier.wait()
                        extra["service_samples"] = [f.result() for f in spikes]
                        pool.shutdown()
                        # The setup pool was closed before launching the 100 threads.
                        # Read the service process only, before verification queries.
                        stats = connection.pool.get_stats()
                        extra["service_pool"] = {
                            key: stats.get(key, 0)
                            for key in (
                                "pool_min",
                                "pool_max",
                                "requests_num",
                                "requests_queued",
                                "requests_wait_ms",
                                "requests_errors",
                            )
                        }
                        continue
                    assert signal == "DONE"
                    break
                cur = cpu()
                pending = depth()
                sys.stdout.write(
                    json.dumps(
                        {
                            "queue": pending,
                            "app_cpu_usec": cur["usage_usec"] - prev["usage_usec"],
                            "throttled_usec": cur["throttled_usec"] - prev["throttled_usec"],
                        }
                    )
                    + "\n"
                )
                assert pending == 0
                prev = cur
                next_sample += 60
            active = 0 if scenario in {"s1", "s3"} else 300
            results = duration * 5 if scenario == "s4" else 400 if scenario == "s3" else 0
            if scenario == "s2":
                assert GameSession.objects.filter(state="active", credited_ms__gt=0).count() == 300
            assert GameSession.objects.count() == results + active
            assert sorted(GameResult.objects.values_list("value", flat=True)) == list(
                range(1, results + 1)
            )
            assert GameResult.objects.count() == results
            assert GameSession.objects.filter(state="active").count() == active
            expected_best = {users[i % 300].pk: i + 1 for i in range(results)}
            if scenario == "s3":
                assert len(extra["service_samples"]) == 100
                assert GameSession.objects.filter(state="finished").count() == 400
                from apps.gameplay.models import GameDailyStats, GamePlayCredit

                extra.update(
                    verify_burst(
                        game.pk,
                        entries,
                        list(GameResult.objects.select_related("session").order_by("value")),
                        list(LeaderboardEntry.objects.all()),
                        list(GamePlayCredit.objects.all()),
                        list(GameDailyStats.objects.all()),
                    )
                )
                expected_best = {user.pk: i + 1 for i, user in enumerate(users)}
                expected_best[special.pk] = 400
            assert dict(LeaderboardEntry.objects.values_list("user_id", "value")) == expected_best
            with connection.cursor() as c:
                c.execute("select deadlocks from pg_stat_database where datname=current_database()")
                assert c.fetchone() == (0,)
            check_worker()
            assert depth() == 0
            sys.stdout.write(
                json.dumps(
                    {
                        "results": results,
                        "active": active,
                        "deadlocks": 0,
                        "verified": True,
                        "db_pool_max": pool_config["max_size"],
                        **extra,
                    }
                )
                + "\n"
            )
        finally:
            worker.terminate()
            proc.terminate()
            worker.wait(timeout=30)
            proc.wait(timeout=30)
            connection.close()
            connection.close_pool()

    run()


if __name__ == "__main__":
    main()
