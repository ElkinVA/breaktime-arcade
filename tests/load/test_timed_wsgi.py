from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from . import timed_wsgi


def test_response_has_numeric_durations_only(monkeypatch):
    clock = iter([1000, 2000, 5000, 6000, 7500, 10000])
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
        "200 OK", [("Content-Type", "text/plain"), ("X-Drill-WSGI", "9:4:4:2")], None
    )
    assert not hasattr(state, "execute")
