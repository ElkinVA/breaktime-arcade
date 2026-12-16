from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from . import timed_wsgi


def test_response_has_numeric_durations_only(monkeypatch):
    monkeypatch.setattr(timed_wsgi._dispatch, "clock", (0, 1000), raising=False)
    clock = iter([3000, 4000, 7000, 8000, 9500, 12000])
    cpu = iter([2000, 6000])
    monkeypatch.setattr(timed_wsgi, "perf_counter_ns", lambda: next(clock))
    monkeypatch.setattr(timed_wsgi, "thread_time_ns", lambda: next(cpu))
    state = SimpleNamespace()

    @contextmanager
    def wrapper(fn):
        state.execute = fn
        try:
            yield
        finally:
            del state.execute

    def request(environ, start_response):
        args = ("private query", ["private parameter"], False, {})
        assert state.execute(Mock(return_value=7), *args) == 7
        with pytest.raises(RuntimeError):
            state.execute(Mock(side_effect=RuntimeError), *args)
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"body"]

    start = Mock()
    assert timed_wsgi.measure(request, SimpleNamespace(execute_wrapper=wrapper), {}, start) == [
        b"body"
    ]
    start.assert_called_once_with(
        "200 OK", [("Content-Type", "text/plain"), ("X-Drill-WSGI", "9:4:4:2:1:2")], None
    )
    assert not hasattr(state, "execute")


def test_wait_stays_with_each_submission_even_after_failure(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    entered, release = Event(), Event()
    ticks = iter([1, 3, 5, 1005, 1006, 1009])
    monkeypatch.setattr(timed_wsgi, "perf_counter_ns", lambda: next(ticks))

    def block():
        entered.set()
        assert release.wait(timeout=5)
        raise ValueError("first request")

    def read_clock(marker, *, expected):
        assert marker == expected
        return timed_wsgi._dispatch.clock

    with timed_wsgi.TimedPool(max_workers=1) as pool:
        first = pool.submit(block)
        assert entered.wait(timeout=5)
        second = pool.submit(read_clock, "second", expected="second")
        release.set()
        with pytest.raises(ValueError, match="first request"):
            first.result(timeout=5)
        assert second.result(timeout=5) == (5, 1005)
        assert pool.submit(read_clock, "third", expected="third").result(timeout=5) == (1006, 1009)
        assert not ThreadPoolExecutor.submit(pool, hasattr, timed_wsgi._dispatch, "clock").result(
            timeout=5
        )
