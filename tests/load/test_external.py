"""Exercise the real S4 schedule offline with an immediate executor and synthetic clock."""

import json
from concurrent.futures import Future
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from . import external


class Immediate:
    def submit(self, action, *args):
        future = Future()
        future.set_result(action(*args))
        return future


class Connection:
    opens = 1
    status = 200
    path = ""
    closed = False

    def __init__(self, path, tls):
        path.append(self)

    def request(self, method, path, body=None, headers=None):
        self.path = path
        if path == "/ping":
            self.status = 204
            return
        assert headers["Host"] == "portal.test:8443"
        if path == "/en/games/":
            assert "Cookie" not in headers
        else:
            assert headers["Cookie"] == "private"
        self.status = (
            204 if path.endswith("/heartbeat") else 201 if path.endswith("/sessions") else 200
        )

    def getresponse(self):
        return self

    def getheader(self, name):
        return {"X-Drill-Secure": "TLSv1.3", "X-Upstream-Headers": "0.000"}[name]

    def read(self):
        if self.status == 204:
            return b""
        if self.path.endswith("/games/"):
            return b"Drill 0"
        if self.path.endswith("/sessions"):
            return b'{"sessionId":"new","ticket":"private"}'
        if self.path.endswith("/leaderboard"):
            return b'{"entries":[]}'
        if self.path.endswith("/result"):
            return b'{"status":"saved","is_personal_best":true}'
        assert self.path.endswith("/new/activate")
        return b"{}"

    def close(self):
        self.closed = True


@pytest.fixture
def inputs(monkeypatch):
    clock = SimpleNamespace(now=0.0)

    def sleep(seconds):
        clock.now += seconds

    monkeypatch.setattr(external, "clock", lambda: clock.now)
    monkeypatch.setattr(external, "time", SimpleNamespace(sleep=sleep, process_time=lambda: 0))
    monkeypatch.setattr(external, "ThreadPoolExecutor", lambda **kwargs: nullcontext(Immediate()))
    monkeypatch.setattr(external, "ssl", Mock())
    monkeypatch.setattr(external, "Tunnel", Connection)
    return {"cert": "", "ids": ["old"] * 300, "headers": [{"Cookie": "private"}] * 300}, []


def test_two_minutes_and_reuse(inputs):
    config, clients = inputs
    report = external.exercise(config, clients, 2)
    assert report["overall"]["count"] == 11400
    assert report["connections"] == 300
    assert report["elapsed_s"] == pytest.approx(120 - 1 / 60)
    assert len(report["ping_ms"]) == 13
    assert set(config["ids"]) == {"new"}
    assert all(c.closed for c in clients)
    assert "private" not in json.dumps(report)


def test_http_error_closes_all_connections(inputs, monkeypatch):
    config, clients = inputs
    first = Connection.getresponse

    def fail(self):
        if self.path == "/en/games/":
            self.status = 503
        return first(self)

    monkeypatch.setattr(Connection, "getresponse", fail)
    with pytest.raises(RuntimeError, match="catalog HTTP 503 at tick 0"):
        external.exercise(config, clients, 1)
    assert len(clients) == 301
    assert all(c.closed for c in clients)


@pytest.mark.parametrize(
    ("scenario", "counts", "seconds"),
    [
        ("s1", {"catalog": 3600}, 60 - 1 / 60),
        ("s2", {"create": 300, "activate": 300, "heartbeat": 300}, 299 / 30 + 299 / 10),
        ("s3", {"result": 300}, 299 / 60),
    ],
)
def test_individual_schedules(inputs, scenario, counts, seconds):
    config, clients = inputs
    trigger = Mock()
    result = external.exercise(config, clients, 1, scenario, trigger)
    assert result["scenario"] == scenario
    assert {k: v["count"] for k, v in result["by_kind"].items()} == counts
    assert result["elapsed_s"] == pytest.approx(seconds)
    assert trigger.call_count == int(scenario == "s3")
    assert all(c.closed for c in clients)
    if scenario == "s3":
        assert len(result["http_samples"]) == 300
