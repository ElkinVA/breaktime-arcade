"""Bounded room throttle denial telemetry.

A deliberate flood of already-throttled room requests must not emit an
unbounded number of structured log lines. The denial counter must still record
every denial exactly, the emitted event must carry only bounded non-identity
fields, and allow/deny plus fail-open decisions must be unchanged.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from django.core.cache import caches
from django.test import override_settings
from redis.exceptions import RedisError
from rest_framework.throttling import SimpleRateThrottle  # type: ignore[import-untyped]

from apps.core.logging import JsonFormatter
from apps.gameplay.api import throttling as gameplay_throttling
from apps.rooms.api import throttling as room_throttling
from apps.rooms.api.throttling import (
    ROOM_THROTTLE_LOG_WINDOW_SECONDS,
    THROTTLE_REJECTED_EVENT,
    RoomReadIpRateThrottle,
    RoomSubjectRateThrottle,
    RoomThrottleTelemetryMixin,
    room_throttle_denial_counts,
)

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}

CLIENT_IP = "203.0.113.10"
SECRET_IP = "198.51.100.77"
SECRET_USER_ID = 987654321
SECRET_SESSION_ID = "secret-session-id"
SECRET_GUEST_ID = "secret-guest-id"
SECRET_IDENTITY_HASH = "secret-identity-hash"

ALLOWED_EVENT_FIELDS = {"event", "scope", "layer", "window", "suppressed"}


class _AnonymousUser:
    is_authenticated = False
    pk = 0


class _AuthenticatedUser:
    is_authenticated = True

    def __init__(self, pk: int) -> None:
        self.pk = pk


class _DecisionBase:
    """Stand-in for the underlying DRF throttle decision in telemetry tests."""

    decision = False

    def allow_request(self, request, view) -> bool:
        return self.decision


class _DenyingSubjectThrottle(RoomThrottleTelemetryMixin, _DecisionBase):
    scope = "rooms_read"
    telemetry_layer = "subject"


class _DenyingIpThrottle(RoomThrottleTelemetryMixin, _DecisionBase):
    scope = "rooms_read_ip"
    telemetry_layer = "ip"


class _AllowingThrottle(RoomThrottleTelemetryMixin, _DecisionBase):
    scope = "rooms_read"
    telemetry_layer = "subject"
    decision = True


def _fake_clock(monkeypatch: pytest.MonkeyPatch, start: float = 1000.0) -> list[float]:
    clock = [start]
    monkeypatch.setattr(room_throttling, "_now", lambda: clock[0])
    return clock


def _capture_events(monkeypatch: pytest.MonkeyPatch) -> Mock:
    logger = Mock()
    monkeypatch.setattr(room_throttling, "logger", logger)
    return logger


def _event_extras(logger: Mock) -> list[dict[str, object]]:
    return [call.kwargs["extra"] for call in logger.info.call_args_list]


def _leaky_request() -> SimpleNamespace:
    return SimpleNamespace(
        user=_AuthenticatedUser(SECRET_USER_ID),
        META={"REMOTE_ADDR": SECRET_IP},
        session={"id": SECRET_SESSION_ID},
        guest_id=SECRET_GUEST_ID,
        identity_hash=SECRET_IDENTITY_HASH,
    )


def test_single_window_burst_emits_one_event_and_counts_every_denial(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_clock(monkeypatch)
    logger = _capture_events(monkeypatch)
    throttle = _DenyingSubjectThrottle()
    request = _leaky_request()

    for _ in range(1000):
        assert throttle.allow_request(request, None) is False

    assert logger.info.call_count == 1
    args, kwargs = logger.info.call_args
    assert args == (THROTTLE_REJECTED_EVENT,)
    assert kwargs["extra"] == {
        "event": THROTTLE_REJECTED_EVENT,
        "scope": "rooms_read",
        "layer": "subject",
        "window": ROOM_THROTTLE_LOG_WINDOW_SECONDS,
        "suppressed": 0,
    }
    assert room_throttle_denial_counts() == {("rooms_read", "subject"): 1000}


def test_burst_spanning_windows_emits_at_most_one_event_per_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _fake_clock(monkeypatch)
    logger = _capture_events(monkeypatch)
    throttle = _DenyingIpThrottle()
    request = _leaky_request()

    for _ in range(10):
        for _ in range(100):
            assert throttle.allow_request(request, None) is False
        clock[0] += ROOM_THROTTLE_LOG_WINDOW_SECONDS

    assert logger.info.call_count == 10
    assert room_throttle_denial_counts() == {("rooms_read_ip", "ip"): 1000}


def test_next_window_event_reports_suppressed_denials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _fake_clock(monkeypatch)
    logger = _capture_events(monkeypatch)
    throttle = _DenyingIpThrottle()
    request = _leaky_request()

    for _ in range(5):
        assert throttle.allow_request(request, None) is False
    assert logger.info.call_count == 1

    clock[0] += ROOM_THROTTLE_LOG_WINDOW_SECONDS
    assert throttle.allow_request(request, None) is False

    assert logger.info.call_count == 2
    assert [extra["suppressed"] for extra in _event_extras(logger)] == [0, 4]
    assert room_throttle_denial_counts() == {("rooms_read_ip", "ip"): 6}


def test_window_is_independent_per_scope_and_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_clock(monkeypatch)
    logger = _capture_events(monkeypatch)
    request = _leaky_request()
    subject = _DenyingSubjectThrottle()
    ip = _DenyingIpThrottle()

    for _ in range(3):
        assert subject.allow_request(request, None) is False
    for _ in range(7):
        assert ip.allow_request(request, None) is False

    assert logger.info.call_count == 2
    assert room_throttle_denial_counts() == {
        ("rooms_read", "subject"): 3,
        ("rooms_read_ip", "ip"): 7,
    }
    assert {extra["scope"] for extra in _event_extras(logger)} == {
        "rooms_read",
        "rooms_read_ip",
    }


def test_event_exposes_only_bounded_fields_and_no_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_clock(monkeypatch)
    logger = _capture_events(monkeypatch)
    throttle = _DenyingSubjectThrottle()
    request = _leaky_request()

    for _ in range(50):
        assert throttle.allow_request(request, None) is False

    assert logger.info.call_count == 1
    extra = logger.info.call_args.kwargs["extra"]
    assert set(extra) == ALLOWED_EVENT_FIELDS

    serialized = repr(extra)
    for secret in (
        SECRET_IP,
        str(SECRET_USER_ID),
        SECRET_SESSION_ID,
        SECRET_GUEST_ID,
        SECRET_IDENTITY_HASH,
    ):
        assert secret not in serialized


def test_json_formatter_emits_only_bounded_denial_fields() -> None:
    record = logging.LogRecord(
        name="apps.rooms",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=THROTTLE_REJECTED_EVENT,
        args=(),
        exc_info=None,
    )
    record.event = THROTTLE_REJECTED_EVENT
    record.scope = "rooms_read_ip"
    record.layer = "ip"
    record.window = ROOM_THROTTLE_LOG_WINDOW_SECONDS
    record.suppressed = 9
    record.ip = SECRET_IP
    record.user_id = SECRET_USER_ID
    record.guest_id = SECRET_GUEST_ID
    record.identity_hash = SECRET_IDENTITY_HASH

    payload = json.loads(JsonFormatter().format(record))

    assert payload["event"] == THROTTLE_REJECTED_EVENT
    assert payload["scope"] == "rooms_read_ip"
    assert payload["layer"] == "ip"
    assert payload["window"] == ROOM_THROTTLE_LOG_WINDOW_SECONDS
    assert payload["suppressed"] == 9
    for key in ("ip", "user_id", "guest_id", "identity_hash", "retry_after"):
        assert key not in payload


@override_settings(CACHES=LOCMEM_CACHES)
def test_real_ip_throttle_allow_and_deny_decisions_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(SimpleRateThrottle, "timer", staticmethod(lambda: clock[0]))
    caches["throttle"].clear()
    logger = _capture_events(monkeypatch)
    request = SimpleNamespace(user=_AnonymousUser(), META={"REMOTE_ADDR": CLIENT_IP})
    view = SimpleNamespace()

    allow = RoomReadIpRateThrottle()
    assert allow.allow_request(request, view) is True
    assert logger.info.call_count == 0

    key = allow.get_cache_key(request, view)
    assert isinstance(key, str)
    caches["throttle"].set(key, [clock[0]] * 1800, timeout=3600)
    deny = RoomReadIpRateThrottle()
    assert deny.allow_request(request, view) is False
    assert logger.info.call_count == 1
    assert room_throttle_denial_counts() == {("rooms_read_ip", "ip"): 1}

    caches["throttle"].delete(key)
    recovered = RoomReadIpRateThrottle()
    assert recovered.allow_request(request, view) is True


@override_settings(CACHES=LOCMEM_CACHES)
def test_real_subject_throttle_allow_and_deny_decisions_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(SimpleRateThrottle, "timer", staticmethod(lambda: clock[0]))
    caches["throttle"].clear()
    logger = _capture_events(monkeypatch)
    request = SimpleNamespace(user=_AuthenticatedUser(42), META={"REMOTE_ADDR": CLIENT_IP})
    view = SimpleNamespace(throttle_scope="rooms_read")

    throttle = RoomSubjectRateThrottle()
    throttle.scope = "rooms_read"
    key = throttle.get_cache_key(request, view)
    assert isinstance(key, str)
    caches["throttle"].set(key, [clock[0]] * 180, timeout=3600)

    assert throttle.allow_request(request, view) is False
    assert logger.info.call_count == 1
    assert room_throttle_denial_counts() == {("rooms_read", "subject"): 1}


def test_fail_open_policy_unchanged_and_no_denial_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_cache(self: object) -> object:
        raise RedisError("throttle cache unavailable")

    monkeypatch.setattr(gameplay_throttling.ThrottleCacheMixin, "cache", property(failing_cache))
    monkeypatch.setattr(gameplay_throttling, "_last_failure_log", -1e9)
    monkeypatch.setattr(gameplay_throttling, "logger", Mock())
    logger = _capture_events(monkeypatch)

    assert RoomReadIpRateThrottle().allow_request(_leaky_request(), SimpleNamespace()) is True
    assert logger.info.call_count == 0
    assert room_throttle_denial_counts() == {}


def test_logging_failure_does_not_change_decisions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_clock(monkeypatch)
    logger = Mock()
    logger.info.side_effect = RuntimeError("log sink unavailable")
    monkeypatch.setattr(room_throttling, "logger", logger)
    request = _leaky_request()

    assert _DenyingSubjectThrottle().allow_request(request, None) is False
    assert _AllowingThrottle().allow_request(request, None) is True
