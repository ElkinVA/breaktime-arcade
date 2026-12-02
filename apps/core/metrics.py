"""Prometheus metrics for the throttle backend.

The counter is intentionally independent of the request identity: labels are
bounded to the throttle scope, a normalized exception class and the
fail-open/fail-closed policy. Metrics recording is best-effort and never
changes the throttle decision.
"""

from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Callable, Iterable

from django.http import HttpRequest, HttpResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    generate_latest,
)
from prometheus_client.multiprocess import MultiProcessCollector
from redis.exceptions import RedisError

_THROTTLE_SCOPE_RE = re.compile(r"^[a-z0-9_]{1,64}$")
_THROTTLE_REGISTRY = CollectorRegistry(auto_describe=True)
_throttle_cache_failures = Counter(
    "ba_throttle_cache_failures",
    "Throttle backend failures (bounded labels; process/multiprocess counter).",
    ("scope", "exception_type", "fail_closed"),
    registry=_THROTTLE_REGISTRY,
)


def _scope_label(scope: str | None) -> str:
    """Return a bounded scope label without accepting arbitrary request data."""
    if scope and _THROTTLE_SCOPE_RE.fullmatch(scope):
        return scope
    return "unknown"


def _exception_label(exc: BaseException) -> str:
    """Normalize exceptions to a small fixed label set."""
    if isinstance(exc, RedisError):
        return "RedisError"
    if isinstance(exc, OSError):
        return "OSError"
    return "other"


def record_throttle_cache_failure(
    scope: str | None,
    exc: BaseException,
    *,
    fail_closed: bool,
) -> None:
    """Increment the Prometheus counter; never let metrics break a request."""
    try:
        _throttle_cache_failures.labels(
            scope=_scope_label(scope),
            exception_type=_exception_label(exc),
            fail_closed="true" if fail_closed else "false",
        ).inc()
    except Exception:
        # A missing/broken multiprocess directory or metrics backend must not
        # change the fail-open/fail-closed decision or the HTTP response.
        return


def render_metrics() -> bytes:
    """Render the current metrics for one internal scrape."""
    multiprocess_dir = os.environ.get("PROMETHEUS_MULTIPROC_DIR", "").strip()
    if multiprocess_dir:
        registry = CollectorRegistry(auto_describe=True)
        MultiProcessCollector(registry, path=multiprocess_dir)
        return generate_latest(registry)
    return generate_latest(_THROTTLE_REGISTRY)


def metrics_enabled() -> bool:
    return os.environ.get("BA_METRICS_ENABLED", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def allowed_networks() -> Iterable[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    raw = os.environ.get("BA_METRICS_ALLOWED_CIDRS", "")
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            yield ipaddress.ip_network(item, strict=False)
        except ValueError:
            continue


def source_allowed(remote_addr: str | None) -> bool:
    """Allow scraping only from configured internal monitoring CIDRs."""
    if not remote_addr:
        return False
    try:
        address = ipaddress.ip_address(remote_addr)
    except ValueError:
        return False
    return any(
        address in network for network in allowed_networks() if address.version == network.version
    )


def metrics_view(request: HttpRequest) -> HttpResponse:
    """Internal-only Prometheus endpoint; disabled unless explicitly enabled."""
    if not metrics_enabled():
        return HttpResponse(status=404)
    if request.method not in {"GET", "HEAD"}:
        response = HttpResponse(status=405)
        response["Allow"] = "GET, HEAD"
        return response
    # A proxy-forwarded request is never a direct monitoring scrape. Reject
    # forwarding headers by key presence (including empty values) even though
    # MetricsMiddleware runs before ClientIPMiddleware rewrites REMOTE_ADDR;
    # this keeps the boundary fail-closed if middleware ordering changes.
    if any(
        header in request.META
        for header in ("HTTP_X_FORWARDED_FOR", "HTTP_X_REAL_IP", "HTTP_FORWARDED")
    ):
        return HttpResponse(status=403)
    if not source_allowed(request.META.get("REMOTE_ADDR")):
        return HttpResponse(status=403)
    try:
        payload = render_metrics()
    except Exception:
        return HttpResponse(status=503)
    response = HttpResponse(payload, content_type=CONTENT_TYPE_LATEST)
    response["Cache-Control"] = "no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class MetricsMiddleware:
    """Serve the scrape path before session/i18n middleware touches the DB.

    Prometheus must be able to scrape while the application database or Redis
    is degraded; the endpoint itself is still disabled/source-checked.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path_info == "/internal/metrics":
            return metrics_view(request)
        return self.get_response(request)
