"""Live Room throttle layers with bounded, identity-free denial telemetry.

Each denying room throttle layer (subject-primary or IP-secondary) is counted
in a process-local, low-cardinality counter keyed by ``(scope, layer)``. The
counter records every denial exactly, so a flood can never hide evidence of the
denials themselves.

The structured ``room.throttle.rejected`` event is deliberately bounded: at
most one event is emitted per ``(scope, layer)`` per
``ROOM_THROTTLE_LOG_WINDOW_SECONDS`` window. The first denial in a window is
logged immediately; further denials inside the same window are only counted
and their number is reported as ``suppressed`` on the next event emitted for
that key. A deliberate flood therefore produces O(windows) log lines instead of
O(requests).

The event exposes only bounded values: ``scope`` (a fixed rate-limit scope
name), ``layer`` (``subject`` or ``ip``), ``window`` (the aggregation window in
seconds) and ``suppressed`` (denials aggregated since the previous event). A
raw IP, user id, guest identity, session id or any hash of them is never
included: even a hash would create a per-client time series, and the
surrounding JSON log already carries ``request_id`` for correlation.

Telemetry is best-effort. A counting or logging failure never changes an
allow/deny decision: ``allow_request`` returns the unmodified throttle result,
and the existing fail-open policy of the resilient throttle mixins is untouched.

No rate limit value or fail-open policy is changed by this module.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter

from apps.gameplay.api.throttling import IpRateThrottle, SubjectScopedRateThrottle

logger = logging.getLogger("apps.rooms")

THROTTLE_REJECTED_EVENT = "room.throttle.rejected"

# One emitted event per (scope, layer) window. This is a fixed local constant,
# not an external alert/threshold configuration.
ROOM_THROTTLE_LOG_WINDOW_SECONDS = 60

# Process-local, low-cardinality counter: the key space is bounded by the fixed
# throttle scopes and the two layers. Identity is never part of the key.
_denial_counts: Counter[tuple[str | None, str]] = Counter()
_suppressed_since_emit: Counter[tuple[str | None, str]] = Counter()
_last_emit_at: dict[tuple[str | None, str], float] = {}
_telemetry_lock = threading.Lock()


def _now() -> float:
    """Monotonic clock indirection so window tests stay deterministic."""
    return time.monotonic()


def room_throttle_denial_counts() -> dict[tuple[str | None, str], int]:
    """Snapshot of the exact per-``(scope, layer)`` denial counter."""
    with _telemetry_lock:
        return dict(_denial_counts)


def reset_room_throttle_telemetry() -> None:
    """Clear process-local telemetry state (test isolation/operator reset)."""
    with _telemetry_lock:
        _denial_counts.clear()
        _suppressed_since_emit.clear()
        _last_emit_at.clear()


def _count_and_emit(scope: str | None, layer: str) -> None:
    key = (scope, layer)
    now = _now()
    with _telemetry_lock:
        # Exact evidence: every denial increments the bounded-key counter.
        _denial_counts[key] += 1
        _suppressed_since_emit[key] += 1
        last_emit = _last_emit_at.get(key)
        if last_emit is not None and now - last_emit < ROOM_THROTTLE_LOG_WINDOW_SECONDS:
            return
        suppressed = _suppressed_since_emit[key] - 1
        _last_emit_at[key] = now
        _suppressed_since_emit[key] = 0

    logger.info(
        THROTTLE_REJECTED_EVENT,
        extra={
            "event": THROTTLE_REJECTED_EVENT,
            "scope": scope,
            "layer": layer,
            "window": ROOM_THROTTLE_LOG_WINDOW_SECONDS,
            "suppressed": suppressed,
        },
    )


def _record_room_denial(scope: str | None, layer: str) -> None:
    """Count a denial and emit at most one bounded event per window."""
    try:
        _count_and_emit(scope, layer)
    except Exception:  # noqa: BLE001 - telemetry must never affect throttling
        return


class RoomThrottleTelemetryMixin:
    """Count denials and emit one bounded structured event per window."""

    telemetry_layer = "ip"

    def allow_request(self, request, view) -> bool:
        allowed = super().allow_request(request, view)  # type: ignore[misc]
        if not allowed:
            _record_room_denial(getattr(self, "scope", None), self.telemetry_layer)
        return bool(allowed)


class RoomSubjectRateThrottle(RoomThrottleTelemetryMixin, SubjectScopedRateThrottle):
    """Subject-primary room bucket (scope comes from the view)."""

    telemetry_layer = "subject"


class RoomIpRateThrottle(RoomThrottleTelemetryMixin, IpRateThrottle):
    """Shared create/join IP bucket (``rooms_ip``)."""

    scope = "rooms_ip"
    telemetry_layer = "ip"


class RoomReadIpRateThrottle(RoomIpRateThrottle):
    """Read IP bucket (``rooms_read_ip``)."""

    scope = "rooms_read_ip"


class RoomCommandIpRateThrottle(RoomIpRateThrottle):
    """Command and leave IP bucket (``rooms_command_ip``)."""

    scope = "rooms_command_ip"
