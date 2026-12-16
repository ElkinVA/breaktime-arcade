"""The operational scrape is private, bounded and isolated from request metrics."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.utils import timezone
from prometheus_client.parser import text_string_to_metric_families

from apps.core import metrics, operations
from apps.pipeline.tasks import publish_due_scheduled_games

PATH = "/internal/metrics?operations=1"


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("BA_METRICS_ENABLED", "1")
    monkeypatch.setenv("BA_METRICS_ALLOWED_CIDRS", "127.0.0.1/32")


def samples(payload):
    return [
        sample
        for group in text_string_to_metric_families(payload.decode())
        for sample in group.samples
    ]


def test_operations_are_private_and_separate(enabled, monkeypatch):
    def forbidden():
        raise AssertionError("unexpected collection")

    monkeypatch.setattr(operations, "render_operations", forbidden)
    client = Client()
    assert client.get(PATH, REMOTE_ADDR="192.0.2.1").status_code == 403
    assert client.get(PATH, HTTP_X_REAL_IP="").status_code == 403
    assert client.post(PATH).status_code == 405
    monkeypatch.setattr(metrics, "render_metrics", lambda: b"")
    idle = client.get("/internal/metrics")
    assert idle.status_code == 200
    assert [(s.name, s.value) for s in samples(idle.content)] == [("ba_request_metrics_enabled", 1)]
    monkeypatch.delenv("BA_METRICS_ENABLED")
    assert client.get(PATH).status_code == 404


def test_operational_failure_has_no_fake_queue_or_error_text(
    enabled, monkeypatch, tmp_path, settings
):
    settings.MEDIA_ROOT = settings.ZIP_PUBLIC_RUNTIME_ROOT = settings.ZIP_PIPELINE_STORAGE_ROOT = (
        tmp_path
    )
    monkeypatch.setattr(
        operations,
        "readiness_checks",
        lambda: {"db": "fail", "cache": "fail", "backup_remote": "stale"},
    )

    def queues(url, names):
        if "zip" in names:
            raise RuntimeError("secret-broker-detail")
        return {"celery": 3, "default": 0}

    monkeypatch.setattr(operations, "queue_depths", queues)
    response = Client().get(PATH)
    assert response.status_code == 200
    data = response.content.decode()
    assert "ba_request_metrics_enabled" not in data
    assert 'ba_probe_success{probe="zip_queue"} 0.0' in data
    assert 'ba_probe_success{probe="backup_remote"} 0.0' in data
    assert 'ba_queue_depth{queue="zip"}' not in data
    assert 'ba_queue_depth{queue="celery"} 3.0' in data
    assert "secret-broker-detail" not in data
    assert "ba_publication_overdue_seconds" not in data


def test_http_and_pipeline_labels_are_bounded(enabled):
    middleware = metrics.MetricsMiddleware(lambda request: HttpResponse(status=503))
    request = RequestFactory().get("/private-user-path/?secret=untrusted")
    assert middleware(request).status_code == 503

    @metrics.observe_stage("zip_import")
    def reject():
        return SimpleNamespace(ok=False)

    @metrics.observe_stage("browser_test")
    def crash():
        raise RuntimeError("do-not-export")

    assert not reject().ok
    with pytest.raises(RuntimeError):
        crash()
    data = metrics.render_metrics()
    assert all(
        value not in data for value in (b"private-user-path", b"untrusted", b"do-not-export")
    )
    rows = samples(data)
    assert any(
        s.name == "ba_http_requests_total" and s.labels == {"status_class": "5xx"} and s.value >= 1
        for s in rows
    )
    for stage, outcome in (("zip_import", "rejected"), ("browser_test", "error")):
        assert any(
            s.name == "ba_pipeline_stage_seconds_count"
            and s.labels == {"stage": stage, "outcome": outcome}
            and s.value >= 1
            for s in rows
        )


@pytest.mark.django_db
def test_scrape_tracks_publication_and_heartbeat(enabled, settings, tmp_path, monkeypatch):
    from uuid import uuid4

    from test_publish_gate_hardening import _game

    from apps.pipeline.models import GameScheduledPublication as Schedule

    settings.MEDIA_ROOT = settings.ZIP_PUBLIC_RUNTIME_ROOT = settings.ZIP_PIPELINE_STORAGE_ROOT = (
        tmp_path
    )
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "operations-tests",
        }
    }
    settings.BA_BACKUP_CHECK_ENABLED = False
    monkeypatch.setattr(operations, "queue_depths", lambda url, queues: dict.fromkeys(queues, 0))
    monkeypatch.setattr(operations, "readiness_checks", lambda: {"db": "ok", "cache": "ok"})
    assert publish_due_scheduled_games() == 0
    assert cache.get(operations.HEARTBEAT_KEY) > 0
    now = timezone.now()
    defaults = {
        "expected_game_status": "draft",
        "expected_leaderboard_epoch": 0,
        "gate_snapshot": {"target": "hidden-version"},
        "game": _game(),
    }
    Schedule.objects.create(
        **defaults, idempotency_key=uuid4(), publish_at=now - timedelta(minutes=10)
    )
    for hours in (0, 2):
        Schedule.objects.create(
            **defaults,
            idempotency_key=uuid4(),
            status="failed",
            publish_at=now - timedelta(hours=3),
            finished_at=now - timedelta(hours=hours),
        )
    payload = Client().get(PATH).content
    assert b"hidden-version" not in payload
    current = {s.name: s.value for s in samples(payload)}
    assert current["ba_publication_overdue_seconds"] >= 600
    assert current["ba_publication_last_success_timestamp_seconds"] > 0
    assert current["ba_publication_failures_last_hour"] == 1
    assert current["ba_quarantine_last_15m"] == 0
    assert current["ba_db_connections"] >= 1


def test_priority_buckets(monkeypatch):
    from unittest.mock import MagicMock

    broker = MagicMock()
    pipe = broker.__enter__.return_value.pipeline.return_value.__enter__.return_value
    pipe.execute.return_value = [0, 1, 2, 3, 4, 5, 6, 7]
    monkeypatch.setattr(operations.redis, "from_url", lambda *_a, **_kw: broker)
    assert operations.queue_depths("redis://unused", ("celery", "default")) == {
        "celery": 6,
        "default": 22,
    }
    assert [c.args[0] for c in pipe.llen.call_args_list][:4] == [
        "celery",
        "celery\x06\x163",
        "celery\x06\x166",
        "celery\x06\x169",
    ]


@pytest.mark.parametrize("limit", ["max", "4096"])
def test_memory_uses_web_cgroup(monkeypatch, tmp_path, limit):
    (tmp_path / "cgroup.controllers").touch()
    (tmp_path / "memory.current").write_text("1024\n")
    (tmp_path / "memory.max").write_text(limit)
    monkeypatch.setattr(operations, "Path", lambda path: tmp_path)
    data = {s.name: s.value for group in operations._memory() for s in group.samples}
    assert data["ba_web_memory_bytes"] == 1024
    if limit == "max":
        assert "ba_web_memory_limit_bytes" not in data
    else:
        assert data["ba_web_memory_limit_bytes"] == 4096


def test_cache_ratio_omits_empty_sample(monkeypatch, settings):
    from unittest.mock import MagicMock

    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "operations-ratio",
        }
    }
    broker = MagicMock()
    info = broker.__enter__.return_value.info
    monkeypatch.setattr(operations.redis, "from_url", lambda *_a, **_kw: broker)
    info.return_value = {"keyspace_hits": 0, "keyspace_misses": 0}
    assert list(operations._cache_stats()) == []
    info.return_value = {"keyspace_hits": 3, "keyspace_misses": 1}
    assert next(iter(operations._cache_stats())).samples[0].value == 0.75


def test_rejected_zip_preflight_is_measured(enabled, tmp_path):
    from apps.pipeline.services.intake import intake_zip

    assert not intake_zip(b"invalid archive", storage_root=tmp_path).ok
    assert any(
        s.name == "ba_pipeline_stage_seconds_count"
        and s.labels == {"stage": "zip_preflight", "outcome": "rejected"}
        and s.value >= 1
        for s in samples(metrics.render_metrics())
    )


@pytest.mark.django_db
def test_latest_full_backup_failure_is_independent_of_readiness(enabled, monkeypatch, settings):
    from apps.crm.models.backup import BackupRun

    settings.BA_BACKUP_CHECK_ENABLED = True
    monkeypatch.setattr(operations, "queue_depths", lambda url, queues: dict.fromkeys(queues, 0))
    monkeypatch.setattr(
        operations, "readiness_checks", lambda: {"db": "ok", "backup": "ok", "cache": "fail"}
    )

    def scrape():
        payload = Client().get(PATH).content
        assert b"sensitive-path" not in payload
        return {s.name: s.value for s in samples(payload)}

    metric = "ba_backup_last_attempt_failed"
    assert metric not in scrape()
    BackupRun.objects.create(type="full", status="success", finished_at=timezone.now())
    assert scrape()[metric] == 0
    BackupRun.objects.create(
        type="full", status="failed", finished_at=timezone.now(), error_message="sensitive-path"
    )
    assert scrape()[metric] == 1
    BackupRun.objects.create(type="full", status="running")
    BackupRun.objects.create(type="restore_check", status="success", finished_at=timezone.now())
    assert scrape()[metric] == 1
    BackupRun.objects.create(type="full", status="success", finished_at=timezone.now())
    assert scrape()[metric] == 0
    settings.BA_BACKUP_CHECK_ENABLED = False
    assert metric not in scrape()


@pytest.mark.django_db
def test_restore_alert_tracks_required_source_across_retries(settings):
    from apps.crm.models.backup import BackupRun
    from apps.crm.services.backup import run_restore_check

    settings.BACKUP_UPLOAD_REQUIRED = True
    settings.BACKUP_REQUIRE_RESTORE_VERIFICATION = True

    def gauge():
        return {m.name: m.samples[0].value for m in operations._backup_attempt()}.get(
            "ba_restore_last_attempt_failed"
        )

    def record(status, source):
        BackupRun.objects.create(
            type="restore_check",
            status=status,
            meta={"restore_source": source},
            verified_at=timezone.now() if status == "success" else None,
        )

    assert gauge() is None
    record("success", "remote")
    assert gauge() == 0
    # No full copy to select. The failure precedes any download or pg_restore.
    failed = run_restore_check(use_remote=True)
    assert failed.status == BackupRun.STATUS_FAILED
    assert gauge() == 1
    record("running", "remote")
    record("success", "local")
    BackupRun.objects.create(type="full", status="success")
    assert gauge() == 1
    record("success", "remote")
    assert gauge() == 0
    record("failed", "local")
    assert gauge() == 0
    settings.BACKUP_UPLOAD_REQUIRED = False
    settings.BACKUP_REQUIRE_RESTORE_VERIFICATION = False
    assert gauge() == 1
    record("success", "local")
    assert gauge() == 0
