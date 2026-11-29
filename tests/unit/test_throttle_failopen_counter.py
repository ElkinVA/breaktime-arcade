"""Fail-open counter and event for throttle-cache outages.

``ResilientThrottleMixin`` must count every cache failure with bounded labels
(scope, exception class, fail_closed) while keeping the existing fail-open
policy and the rate-limited ``throttle.cache_failed`` log. The event must never
carry a raw IP, user, session or guest identifier.
"""

from __future__ import annotations

import contextlib
import json
import logging
import threading
from collections.abc import Iterator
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


# ---------------------------------------------------------------------------
# Real logging.Handler / Formatter failure (not a mocked logger)
#
# The tests above replace the module ``logger`` with a Mock whose ``error``
# raises. These tests complement that by dispatching through the *real*
# ``apps.gameplay.api.throttling`` logger to a real ``logging.Handler`` whose
# ``emit`` raises, and separately to a real ``logging.Formatter`` that raises.
# Because the production code guards ``logger.error`` with
# ``contextlib.suppress(Exception)``, a raising sink must not escape
# ``allow_request`` or change the fail-open/fail-closed decision.
# ---------------------------------------------------------------------------


def _raising_sink_message() -> str:
    """Sink failure text that must never leak into the bounded event fields."""
    return (
        f"logging sink failed: {SECRET_IP} {SECRET_USER_ID} "
        f"{SECRET_SESSION_ID} {SECRET_GUEST_ID} {SECRET_BACKEND_DETAIL}"
    )


class _RaisingEmitHandler(logging.Handler):
    """Real ``logging.Handler`` whose ``emit`` raises like a broken sink."""

    def __init__(self) -> None:
        super().__init__(level=logging.NOTSET)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)
        raise RuntimeError(_raising_sink_message())


class _RaisingFormatter(logging.Formatter):
    """Real ``logging.Formatter`` that fails while formatting a record."""

    def __init__(self) -> None:
        super().__init__()
        self.format_calls = 0

    def format(self, record: logging.LogRecord) -> str:
        self.format_calls += 1
        raise RuntimeError(_raising_sink_message())


class _FormattingHandler(logging.Handler):
    """Real handler that formats the record without swallowing the failure.

    ``StreamHandler`` catches formatter errors via ``handleError``; this handler
    deliberately calls ``self.format(record)`` directly so a formatter failure
    propagates out of real logging dispatch, exactly like a broken sink.
    """

    def __init__(self, formatter: logging.Formatter) -> None:
        super().__init__(level=logging.NOTSET)
        self.setFormatter(formatter)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)
        self.format(record)


@contextlib.contextmanager
def _isolated_throttle_logger() -> Iterator[logging.Logger]:
    """Yield the real throttle logger with isolated handlers/level/dispatch.

    All global logging state used here (handlers, level, propagation, disabled
    flag, global ``logging.disable`` level) is snapshotted and restored in a
    ``finally``, so a raising sink cannot leak into other tests.
    """
    target = logging.getLogger("apps.gameplay.api.throttling")
    saved_handlers = list(target.handlers)
    saved_level = target.level
    saved_propagate = target.propagate
    saved_disabled = target.disabled
    saved_disable = logging.root.manager.disable
    try:
        target.handlers[:] = []
        target.setLevel(logging.ERROR)
        target.propagate = False
        target.disabled = False
        logging.disable(logging.NOTSET)
        yield target
    finally:
        target.handlers[:] = saved_handlers
        target.setLevel(saved_level)
        target.propagate = saved_propagate
        target.disabled = saved_disabled
        logging.disable(saved_disable)


def _assert_bounded_record(record: logging.LogRecord, *, scope: str, fail_closed: bool) -> None:
    """The emitted event carries only bounded, identity-free fields."""
    assert record.name == "apps.gameplay.api.throttling"
    assert record.levelno == logging.ERROR
    assert record.getMessage() == throttling.THROTTLE_CACHE_FAILED_EVENT
    assert record.event == throttling.THROTTLE_CACHE_FAILED_EVENT
    assert record.scope == scope
    assert record.error == "RedisError"
    assert record.fail_closed is fail_closed
    # No raw exception text is attached: the event carries only the class name.
    assert record.exc_info is None
    assert record.exc_text is None
    bounded = {
        "message": record.getMessage(),
        "event": record.event,
        "scope": record.scope,
        "error": record.error,
        "fail_closed": record.fail_closed,
    }
    serialized = repr(bounded)
    for secret in (
        SECRET_IP,
        str(SECRET_USER_ID),
        SECRET_SESSION_ID,
        SECRET_GUEST_ID,
        SECRET_BACKEND_DETAIL,
    ):
        assert secret not in serialized


def test_real_raising_handler_propagates_through_logging_dispatch() -> None:
    """Control: the real sink failure is not swallowed by logging itself.

    Without this control a passing guard test could be vacuous if the handler
    silently swallowed its own error. Real ``logging`` dispatch propagates it.
    """
    handler = _RaisingEmitHandler()

    with _isolated_throttle_logger() as target:
        assert target is throttling.logger
        target.addHandler(handler)
        with pytest.raises(RuntimeError):
            target.error(throttling.THROTTLE_CACHE_FAILED_EVENT)

    assert len(handler.records) == 1


def test_isolated_throttle_logger_restores_global_logging_state() -> None:
    """The isolation helper must not leak handlers, level or disable state."""
    target = logging.getLogger("apps.gameplay.api.throttling")
    before_handlers = list(target.handlers)
    before_level = target.level
    before_propagate = target.propagate
    before_disabled = target.disabled
    before_disable = logging.root.manager.disable

    with _isolated_throttle_logger() as isolated:
        assert isolated is target
        assert target.handlers == []
        assert target.level == logging.ERROR
        assert target.propagate is False
        assert target.disabled is False
        assert logging.root.manager.disable == logging.NOTSET

    assert target.handlers == before_handlers
    assert target.level == before_level
    assert target.propagate == before_propagate
    assert target.disabled == before_disabled
    assert logging.root.manager.disable == before_disable


def test_real_handler_emit_failure_does_not_escape_fail_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A raising real handler must not escape ``allow_request`` (fail-open)."""
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    handler = _RaisingEmitHandler()
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    with _isolated_throttle_logger() as target:
        assert target is throttling.logger
        target.addHandler(handler)
        # No try/except: a leak from the real handler would fail this test.
        assert RoomReadIpRateThrottle().allow_request(request, view) is True

    after = throttling.throttle_failure_counts()
    assert len(handler.records) == 1
    _assert_bounded_record(handler.records[0], scope="rooms_read_ip", fail_closed=False)
    assert _delta(before, after, ("rooms_read_ip", "RedisError", False)) == 1
    assert sum(after.values()) - sum(before.values()) == 1


def test_real_handler_emit_failure_does_not_escape_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A raising real handler must not escape ``allow_request`` (fail-closed)."""
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    handler = _RaisingEmitHandler()
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    with _isolated_throttle_logger() as target:
        assert target is throttling.logger
        target.addHandler(handler)
        # No try/except: a leak from the real handler would fail this test.
        assert throttling.ReportsIpRateThrottle().allow_request(request, view) is False

    after = throttling.throttle_failure_counts()
    assert len(handler.records) == 1
    _assert_bounded_record(handler.records[0], scope="reports_ip", fail_closed=True)
    assert _delta(before, after, ("reports_ip", "RedisError", True)) == 1
    assert sum(after.values()) - sum(before.values()) == 1


def test_real_formatter_failure_does_not_escape_fail_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A raising real ``logging.Formatter`` must not escape ``allow_request``."""
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    _install_failing_cache(monkeypatch)
    formatter = _RaisingFormatter()
    handler = _FormattingHandler(formatter)
    before = throttling.throttle_failure_counts()
    request = _request()
    view = SimpleNamespace()

    with _isolated_throttle_logger() as target:
        assert target is throttling.logger
        target.addHandler(handler)
        # No try/except: a formatter leak would fail this test.
        assert RoomReadIpRateThrottle().allow_request(request, view) is True

    after = throttling.throttle_failure_counts()
    assert formatter.format_calls == 1
    assert len(handler.records) == 1
    _assert_bounded_record(handler.records[0], scope="rooms_read_ip", fail_closed=False)
    assert _delta(before, after, ("rooms_read_ip", "RedisError", False)) == 1
    assert sum(after.values()) - sum(before.values()) == 1
