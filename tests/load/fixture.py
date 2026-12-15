"""Isolated Docker fixture. Its stdout is a private control pipe, never a log."""

from __future__ import annotations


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
    assert connection.introspection.table_names() == []
    call_command("migrate", interactive=False, verbosity=0)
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
        for k, g in enumerate([game, _game(technical_id="second"), _game(technical_id="third")]):
            GameTranslation.objects.create(
                game=g,
                language=language,
                name=f"Drill {k}",
                slug=f"drill-{k}",
                short_description="preview",
                description="summary",
            )
        import json
        import os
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

        proc = subprocess.Popen(
            [
                "/opt/venv/bin/gunicorn",
                "config.wsgi:application",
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
            ]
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
            now = timezone.now()

            entries = GameSession.objects.bulk_create(
                [
                    GameSession(
                        game=game,
                        score_rules=score_rules_snapshot(game),
                        game_version=game.current_version,
                        subject_type="user",
                        subject_id=users[i].pk,
                        mode="user",
                        state="active",
                        seed=f"seed-{i}",
                        max_session_seconds=1800,
                        credited_ms=30000 if i < 150 else 0,
                        activated_at=now - timedelta(seconds=60 - i / 5),
                        last_heartbeat_at=now - timedelta(seconds=30 - (i % 150) / 5),
                    )
                    for i in range(300)
                ]
            )
            ids = [str(entry.pk) for entry in entries]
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
                    assert sys.stdin.readline().strip() == "DONE"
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
            assert GameSession.objects.count() == duration * 5 + 300
            assert sorted(GameResult.objects.values_list("value", flat=True)) == list(
                range(1, duration * 5 + 1)
            )
            assert GameResult.objects.count() == duration * 5
            assert GameSession.objects.filter(state="active").count() == 300
            assert dict(LeaderboardEntry.objects.values_list("user_id", "value")) == {
                users[i % 300].pk: i + 1 for i in range(duration * 5)
            }
            with connection.cursor() as c:
                c.execute("select deadlocks from pg_stat_database where datname=current_database()")
                assert c.fetchone() == (0,)
            check_worker()
            assert depth() == 0
            sys.stdout.write(
                json.dumps(
                    {"results": duration * 5, "active": 300, "deadlocks": 0, "verified": True}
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
