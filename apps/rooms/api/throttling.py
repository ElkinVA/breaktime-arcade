"""Live Room throttle layers with low-cardinality denial telemetry.

Each denying room throttle layer (subject-primary or IP-secondary) emits one
``room.throttle.rejected`` event. The event carries only bounded values:
``scope`` (a fixed rate-limit scope name), ``layer`` (``subject`` or ``ip``)
and ``retry_after`` (the same wait used for the ``Retry-After`` header).

Client identity is deliberately omitted. A raw IP, user id, guest identity or
session id would be high-cardinality and privacy-sensitive, and even a hash of
one of them would create a per-client time series. Operators can correlate an
event with the request id in the surrounding JSON log without adding identity
labels to the metric.

The IP key itself still uses the existing ``_client_ip`` helper (IPv6 /64).
Telemetry failures never change throttle policy: the event is best-effort and
any error while reading the wait value yields ``retry_after=None``.

No rate limit value or fail-open policy is changed by this module.
"""

from __future__ import annotations

import logging
from typing import Protocol, cast

from apps.gameplay.api.throttling import IpRateThrottle, SubjectScopedRateThrottle

logger = logging.getLogger("apps.rooms")

THROTTLE_REJECTED_EVENT = "room.throttle.rejected"


class _Waitable(Protocol):
    def wait(self) -> object: ...


def _retry_after(throttle: object) -> int | None:
    """Return the seconds DRF will advertise, without breaking the request."""
    try:
        wait = cast(_Waitable, throttle).wait()
    except Exception:  # noqa: BLE001 - telemetry must never affect throttling
        return None
    if isinstance(wait, (int, float)):
        return max(0, int(wait))
    return None


class RoomThrottleTelemetryMixin:
    """Emit one structured event when a room throttle denies a request."""

    telemetry_layer = "ip"

    def allow_request(self, request, view) -> bool:
        allowed = super().allow_request(request, view)  # type: ignore[misc]
        if not allowed:
            logger.info(
                THROTTLE_REJECTED_EVENT,
                extra={
                    "event": THROTTLE_REJECTED_EVENT,
                    "scope": getattr(self, "scope", None),
                    "layer": self.telemetry_layer,
                    "retry_after": _retry_after(self),
                },
            )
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
