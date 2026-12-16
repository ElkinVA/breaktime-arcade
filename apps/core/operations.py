"""Low-frequency internal probes. No connection or query on public request paths."""

from __future__ import annotations

import shutil
from collections.abc import Iterable
from datetime import timedelta
from pathlib import Path

import redis
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Min, Q
from django.utils import timezone
from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily

from apps.core.health import readiness_checks

HEARTBEAT_KEY = "ba:scheduled-publication:last-success"


def queue_depths(url: str, queues: tuple[str, ...]) -> dict[str, int]:
    """Count waiting messages in Kombu Redis transport's default priority buckets."""
    with (
        redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) as broker,
        broker.pipeline(transaction=False) as pipe,
    ):
        for queue in queues:
            for priority in (0, 3, 6, 9):
                pipe.llen(f"{queue}\x06\x16{priority}" if priority else queue)
        counts = pipe.execute()
    return {name: sum(counts[i * 4 : i * 4 + 4]) for i, name in enumerate(queues)}


def _publication() -> Iterable[GaugeMetricFamily]:
    from apps.pipeline.models import GameScheduledPublication as Schedule

    now = timezone.now()
    states = Schedule.Status
    stats = Schedule.objects.filter(
        Q(status__in=[states.PENDING, states.RUNNING])
        | Q(status__in=[states.FAILED, states.EXPIRED], finished_at__gte=now - timedelta(hours=1))
    ).aggregate(
        oldest=Min(
            "publish_at", filter=Q(status__in=[states.PENDING, states.RUNNING], publish_at__lte=now)
        ),
        failed=Count(
            "pk",
            filter=Q(
                status__in=[states.FAILED, states.EXPIRED],
                finished_at__gte=now - timedelta(hours=1),
            ),
        ),
        lost=Count("pk", filter=Q(status=states.RUNNING, claim_expires_at__lt=now)),
    )
    lag = (now - stats["oldest"]).total_seconds() if stats["oldest"] else 0
    yield GaugeMetricFamily(
        "ba_publication_overdue_seconds",
        "Age of the oldest unfinished due publication.",
        value=lag,
    )
    yield GaugeMetricFamily(
        "ba_publication_failures_last_hour",
        "Failed or expired requests in the last hour.",
        value=stats["failed"],
    )
    yield GaugeMetricFamily(
        "ba_publication_expired_leases",
        "Running releases with an expired worker lease.",
        value=stats["lost"],
    )


def _backup_attempt() -> Iterable[GaugeMetricFamily]:
    from apps.crm.models.backup import BackupRun

    # Readiness can still use an earlier verified artifact. Report a failed
    # attempt until a newer full backup succeeds, including during retries.
    terminal = BackupRun.objects.filter(
        status__in=[BackupRun.STATUS_FAILED, BackupRun.STATUS_SUCCESS],
    ).order_by("-started_at", "-id")
    restores = terminal.filter(type=BackupRun.TYPE_RESTORE_CHECK)
    if settings.BACKUP_UPLOAD_REQUIRED or settings.BACKUP_REQUIRE_RESTORE_VERIFICATION:
        # A manual local recovery is useful but cannot clear a remote failure.
        restores = restores.filter(meta__restore_source="remote")
    for name, label, attempts in (
        ("ba_backup_last_attempt_failed", "full backup", terminal.filter(type=BackupRun.TYPE_FULL)),
        ("ba_restore_last_attempt_failed", "restore check", restores),
    ):
        status = attempts.values_list("status", flat=True).first()
        if status is not None:
            yield GaugeMetricFamily(
                name,
                f"Failure of the newest {label} attempt with a terminal status.",
                value=int(status == BackupRun.STATUS_FAILED),
            )


def _database() -> Iterable[GaugeMetricFamily]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT numbackends FROM pg_stat_database WHERE datname = current_database()"
        )
        count = cursor.fetchone()[0]
    yield GaugeMetricFamily(
        "ba_db_connections", "Connections to the current PostgreSQL database.", value=count
    )
    pool = getattr(connection, "pool", None)
    if pool is not None:
        stats = pool.get_stats()
        sample = GaugeMetricFamily(
            "ba_db_pool_connections",
            "Pool in the worker serving this scrape, including the scrape connection.",
            labels=["state"],
        )
        sample.add_metric(["available"], stats["pool_available"])
        sample.add_metric(["allocated"], stats["pool_size"])
        sample.add_metric(["limit"], stats["pool_max"])
        yield sample


def _cache_stats() -> Iterable[GaugeMetricFamily]:
    location = settings.CACHES["default"]["LOCATION"]
    if not isinstance(location, str):
        raise ValueError("Expected a single Redis cache URL")
    with redis.from_url(location, socket_timeout=1, socket_connect_timeout=1) as client:
        stats = client.info("stats")
    hits = stats["keyspace_hits"]
    total = hits + stats["keyspace_misses"]
    if total:
        yield GaugeMetricFamily(
            "ba_cache_hit_ratio",
            "Redis cache hit ratio since last stats reset.",
            value=hits / total,
        )


def _memory() -> Iterable[GaugeMetricFamily]:
    # Never substitute host RAM for the web container's cgroup.
    root = Path("/sys/fs/cgroup")
    if (root / "cgroup.controllers").exists():
        current, limit = root / "memory.current", root / "memory.max"
    else:
        current = root / "memory/memory.usage_in_bytes"
        limit = root / "memory/memory.limit_in_bytes"
    used = int(current.read_text())
    bound = limit.read_text().strip()
    yield GaugeMetricFamily("ba_web_memory_bytes", "Memory usage of web cgroup.", value=used)
    if bound != "max" and 0 < int(bound) < 2**60:
        yield GaugeMetricFamily(
            "ba_web_memory_limit_bytes", "Memory limit of web cgroup.", value=int(bound)
        )


def _storage() -> Iterable[GaugeMetricFamily]:
    usage = GaugeMetricFamily(
        "ba_storage_used_ratio",
        "Used fraction on filesystems visible to web.",
        labels=["volume"],
    )
    for name, path in (
        ("runtime", settings.ZIP_PUBLIC_RUNTIME_ROOT),
        ("media", settings.MEDIA_ROOT),
        ("pipeline", settings.ZIP_PIPELINE_STORAGE_ROOT),
    ):
        root = Path(path)
        # The pipeline creates its own child directory on first use.
        if name == "pipeline" and not root.exists():
            root = root.parent
        size = shutil.disk_usage(root)
        usage.add_metric([name], 1 - size.free / size.total)
    yield usage


def _heartbeat() -> Iterable[GaugeMetricFamily]:
    last = cache.get(HEARTBEAT_KEY)
    yield GaugeMetricFamily(
        "ba_publication_last_success_timestamp_seconds",
        "Last completed scheduler tick, zero when missing.",
        value=float(last or 0),
    )


def _quarantine() -> Iterable[GaugeMetricFamily]:
    from apps.gameplay.models import GameResult

    recent = GameResult.objects.filter(
        is_quarantined=True, is_test=False, created_at__gte=timezone.now() - timedelta(minutes=15)
    ).count()
    yield GaugeMetricFamily(
        "ba_quarantine_last_15m", "New non-test results currently quarantined.", value=recent
    )


def _measure() -> Iterable[GaugeMetricFamily]:
    """A failed collector reports failure, never a fabricated zero measurement."""
    probes = GaugeMetricFamily(
        "ba_probe_success",
        "Successful collection or dependency check.",
        labels=["probe"],
    )
    checks = readiness_checks()
    for key, state in checks.items():
        probes.add_metric([key], int(state == "ok"))
    depth = GaugeMetricFamily("ba_queue_depth", "Messages awaiting a worker.", labels=["queue"])
    for name, url, queues in (
        ("default_queues", settings.CELERY_BROKER_URL, ("celery", "default")),
        ("zip_queue", settings.CELERY_ZIP_BROKER_URL, ("zip",)),
    ):
        try:
            for queue, count in queue_depths(url, queues).items():
                depth.add_metric([queue], count)
        except Exception:
            probes.add_metric([name], 0)
        else:
            probes.add_metric([name], 1)
    for name, probe, dependency in (
        ("scheduler", _heartbeat, "cache"),
        ("publication", _publication, "db"),
        ("quarantine", _quarantine, "db"),
        ("database", _database, "db"),
        ("backup_attempt", _backup_attempt, "db"),
        ("cache_stats", _cache_stats, "cache"),
        ("memory", _memory, None),
        ("storage", _storage, None),
    ):
        if name == "backup_attempt" and not settings.BA_BACKUP_CHECK_ENABLED:
            continue
        if dependency and checks.get(dependency) != "ok":
            continue
        try:
            yield from probe()
        except Exception:
            probes.add_metric([name], 0)
        else:
            probes.add_metric([name], 1)
    yield depth
    yield probes


class OperationsCollector:
    def collect(self) -> Iterable[GaugeMetricFamily]:
        return _measure()


def render_operations() -> bytes:
    # Per-scrape samples must never persist as per-worker multiprocess gauges.
    registry = CollectorRegistry()
    registry.register(OperationsCollector())
    return generate_latest(registry)
