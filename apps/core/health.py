"""Пробы живучести и готовности (§2.23)."""

from __future__ import annotations

import redis
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, JsonResponse


def healthz(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


def _probe_database() -> None:
    # Do not change the timeout of normal requests or check out a second
    # connection when this thread already holds one.
    if getattr(connection, "connection", None) is None:
        pool = getattr(connection, "pool", None)
        if pool is not None:
            pool.open()
            with pool.connection(timeout=2) as session, session.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            return
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()


def readiness_checks() -> dict[str, str]:
    checks: dict[str, str] = {}

    try:
        _probe_database()
        checks["db"] = "ok"
    except Exception:
        checks["db"] = "fail"

    try:
        cache.set("ba:readyz", "1", 10)
        checks["cache"] = "ok" if cache.get("ba:readyz") == "1" else "fail"
    except Exception:
        checks["cache"] = "fail"

    try:
        client = redis.from_url(settings.CELERY_BROKER_URL, socket_timeout=3)
        checks["broker"] = "ok" if client.ping() else "fail"
    except Exception:
        checks["broker"] = "fail"

    backup_enabled = getattr(settings, "BA_BACKUP_CHECK_ENABLED", False)
    upload_required = getattr(settings, "BACKUP_UPLOAD_REQUIRED", False)
    restore_required = getattr(settings, "BACKUP_REQUIRE_RESTORE_VERIFICATION", False)
    if checks["db"] != "ok":
        # Language and backup state both require database access. Preserve
        # their monitoring labels without waiting on the same outage again.
        checks["i18n"] = "fail"
        if backup_enabled:
            checks["backup"] = "fail"
            if upload_required or restore_required:
                checks["backup_local"] = "fail"
            if upload_required:
                checks["backup_remote"] = "fail"
            if restore_required:
                checks["backup_restore"] = "fail"
        return checks

    try:
        from apps.i18n.services.accept_language import is_fallback_language_active

        checks["i18n"] = "ok" if is_fallback_language_active() else "fail"
    except Exception:
        checks["i18n"] = "fail"

    if backup_enabled:
        try:
            from apps.crm.services.backup import (
                backup_readiness_status,
                latest_backup_age_hours,
            )

            if upload_required or restore_required:
                status = backup_readiness_status()
                checks["backup"] = str(status["overall"])
                checks["backup_local"] = str(status["local"])
                if upload_required:
                    checks["backup_remote"] = str(status["remote"])
                if restore_required:
                    checks["backup_restore"] = str(status["restore"])
            else:
                # Dev/staging local-only mode keeps the established vocabulary.
                age = latest_backup_age_hours()
                stale_hours = getattr(settings, "BA_BACKUP_STALE_HOURS", 48)
                if age is None:
                    checks["backup"] = "missing"
                elif age > stale_hours:
                    checks["backup"] = "stale"
                else:
                    checks["backup"] = "ok"
        except Exception:
            checks["backup"] = "fail"

    return checks


def readyz(request: HttpRequest) -> JsonResponse:
    checks = readiness_checks()
    # A missing or stale backup is a readiness failure when backup checking is
    # enabled: production must not claim readiness before the DR path exists.
    ready = all(v == "ok" for v in checks.values())
    return JsonResponse(
        {"status": "ready" if ready else "degraded", "checks": checks}, status=200 if ready else 503
    )
