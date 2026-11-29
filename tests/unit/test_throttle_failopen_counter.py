"""Fail-open counter and event for throttle-cache outages.

``ResilientThrottleMixin`` must count every cache failure with bounded labels
(scope, exception class, fail_closed) while keeping the existing fail-open
policy and the rate-limited ``throttle.cache_failed`` log. The event must never
carry a raw IP, user, session or guest identifier.
"""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from redis.exceptions import RedisError

from apps.core.logging import JsonFormatter
from apps.gameplay.api import throttling
from apps.rooms.api.throttling import RoomCommandIpRateThrottle, RoomReadIpRateThrottle

type FailureLabels = tuple[str | None, str, bool]

SECRET_IP = "198.51.100.77"
SECRET_USER_ID = 987654321
SECRET_BACKEND_DETAIL = "secret backend detail"
SECRET_SESSION_ID = "secret-session-id"
SECRET_GUEST_ID = "secret-guest-id"


class _AnonymousUser:
    is_authenticated = False

    def __init__(self, pk: int) -> None:
        self.pk = pk


def _request() -> SimpleNamespace:
    return SimpleNamespace(
        user=_AnonymousUser(SECRET_USER_ID),
        META={"REMOTE_ADDR": SECRET_IP},
        session={"id": SECRET_SESSION_ID},
        guest_id=SECRET_GUEST_ID,
    )


def _failing_cache(self: object) -> object:
    raise RedisError(SECRET_BACKEND_DETAIL)


def _install_failing_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(throttling.ThrottleCacheMixin, "cache", property(_failing_cache))


def _install_failing_cache_with(
    monkeypatch: pytest.MonkeyPatch, error_type: type[BaseException]
) -> None:
    def failing_cache(self: object) -> object:
        raise error_type(SECRET_BACKEND_DETAIL)

    monkeypatch.setattr(throttling.ThrottleCacheMixin, "cache", property(failing_cache))


def _delta(
    before: dict[FailureLabels, int],
    after: dict[FailureLabels, int],
    labels: FailureLabels,
) -> int:
    return after.get(labels, 0) - before.get(labels, 0)


def test_redis_error_increments_counter_for_room_read_and_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    assert RoomReadIpRateThrottle().allow_request(request, view) is True
    assert RoomCommandIpRateThrottle().allow_request(request, view) is True

    after = throttling.throttle_failure_counts()
    assert _delta(before, after, ("rooms_read_ip", "RedisError", False)) == 1
    assert _delta(before, after, ("rooms_command_ip", "RedisError", False)) == 1


def test_fail_closed_scope_is_counted_and_still_denies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    assert throttling.ReportsIpRateThrottle().allow_request(request, view) is False

    after = throttling.throttle_failure_counts()
    assert _delta(before, after, ("reports_ip", "RedisError", True)) == 1


def test_os_error_is_counted_and_still_fails_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache_with(monkeypatch, OSError)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    assert RoomReadIpRateThrottle().allow_request(request, view) is True

    after = throttling.throttle_failure_counts()
    assert _delta(before, after, ("rooms_read_ip", "OSError", False)) == 1


def test_concurrent_failures_are_all_counted_and_log_is_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache_with(monkeypatch, RedisError)
    logger = Mock()
    monkeypatch.setattr(throttling, "logger", logger)
    labels: FailureLabels = ("rooms_read_ip", "RedisError", False)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()
    workers = 32
    barrier = threading.Barrier(workers)

    def hit() -> None:
        barrier.wait(timeout=30)
        assert RoomReadIpRateThrottle().allow_request(request, view) is True

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(hit) for _ in range(workers)]
        for future in futures:
            future.result()

    after = throttling.throttle_failure_counts()
    # Every concurrent failure increments the exact counter exactly once.
    assert _delta(before, after, labels) == workers
    # The 60-second window is atomic with the counter: the first failure emits
    # one event and the remaining ones are coalesced instead of flooding logs.
    assert logger.error.call_count == 1


def test_cache_failed_event_is_rate_limited_and_carries_no_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    logger = Mock()
    monkeypatch.setattr(throttling, "logger", logger)
    request = _request()
    view = SimpleNamespace()

    assert RoomReadIpRateThrottle().allow_request(request, view) is True
    assert RoomReadIpRateThrottle().allow_request(request, view) is True

    assert logger.error.call_count == 1
    args, kwargs = logger.error.call_args
    assert args == (throttling.THROTTLE_CACHE_FAILED_EVENT,)
    extra = kwargs["extra"]
    assert extra == {
        "event": throttling.THROTTLE_CACHE_FAILED_EVENT,
        "scope": "rooms_read_ip",
        "error": "RedisError",
        "fail_closed": False,
    }
    serialized = repr(extra)
    assert SECRET_IP not in serialized
    assert str(SECRET_USER_ID) not in serialized
    assert SECRET_SESSION_ID not in serialized
    assert SECRET_GUEST_ID not in serialized
    assert SECRET_BACKEND_DETAIL not in serialized


def _broken_logger(monkeypatch: pytest.MonkeyPatch) -> tuple[Mock, list[bool]]:
    """Logger whose ``error`` raises, as a broken handler/formatter would.

    Also records whether the counter lock was held while the log sink ran.
    """
    lock_held: list[bool] = []

    def raise_from_log(_message: str, *, extra: dict[str, object]) -> None:
        lock_held.append(throttling._throttle_failure_counts_lock.locked())
        raise RuntimeError(
            f"formatter failed: {SECRET_IP} {SECRET_USER_ID} "
            f"{SECRET_SESSION_ID} {SECRET_GUEST_ID} {SECRET_BACKEND_DETAIL}"
        )

    logger = Mock()
    logger.error.side_effect = raise_from_log
    monkeypatch.setattr(throttling, "logger", logger)
    return logger, lock_held


def _assert_bounded_event(logger: Mock, *, scope: str, fail_closed: bool) -> None:
    args, kwargs = logger.error.call_args
    assert args == (throttling.THROTTLE_CACHE_FAILED_EVENT,)
    extra = kwargs["extra"]
    assert extra == {
        "event": throttling.THROTTLE_CACHE_FAILED_EVENT,
        "scope": scope,
        "error": "RedisError",
        "fail_closed": fail_closed,
    }
    serialized = repr(extra)
    for secret in (
        SECRET_IP,
        str(SECRET_USER_ID),
        SECRET_SESSION_ID,
        SECRET_GUEST_ID,
        SECRET_BACKEND_DETAIL,
    ):
        assert secret not in serialized


def test_broken_logger_keeps_fail_open_and_counts_every_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    logger, lock_held = _broken_logger(monkeypatch)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    # A failing log sink must not escape allow_request for either request.
    assert RoomReadIpRateThrottle().allow_request(request, view) is True
    assert RoomReadIpRateThrottle().allow_request(request, view) is True

    after = throttling.throttle_failure_counts()
    assert _delta(before, after, ("rooms_read_ip", "RedisError", False)) == 2
    # The second failure was coalesced by the 60-second window, not lost from
    # the counter; only the bounded event reaches the (broken) sink.
    assert logger.error.call_count == 1
    assert lock_held == [False]
    _assert_bounded_event(logger, scope="rooms_read_ip", fail_closed=False)


def test_broken_logger_keeps_fail_closed_and_counts_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    logger, lock_held = _broken_logger(monkeypatch)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    assert throttling.ReportsIpRateThrottle().allow_request(request, view) is False

    after = throttling.throttle_failure_counts()
    assert _delta(before, after, ("reports_ip", "RedisError", True)) == 1
    assert logger.error.call_count == 1
    assert lock_held == [False]
    _assert_bounded_event(logger, scope="reports_ip", fail_closed=True)


def test_json_formatter_exposes_only_bounded_cache_failure_fields() -> None:
    record = logging.LogRecord(
        name="apps.gameplay.api.throttling",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg=throttling.THROTTLE_CACHE_FAILED_EVENT,
        args=(),
        exc_info=None,
    )
    record.event = throttling.THROTTLE_CACHE_FAILED_EVENT
    record.scope = "rooms_command_ip"
    record.error = "RedisError"
    record.fail_closed = False
    record.ip = SECRET_IP
    record.user_id = SECRET_USER_ID
    record.guest_id = SECRET_GUEST_ID

    payload = json.loads(JsonFormatter().format(record))

    assert payload["event"] == throttling.THROTTLE_CACHE_FAILED_EVENT
    assert payload["scope"] == "rooms_command_ip"
    assert payload["error"] == "RedisError"
    assert payload["fail_closed"] is False
    for key in ("ip", "user_id", "guest_id"):
        assert key not in payload
