"""Exercise the real S4 schedule offline with an immediate executor and synthetic clock."""

import gzip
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
    sock = True
    connect_ms = 0.0
    status = 200
    path = ""
    closed = False

    def __init__(self, path, tls, clock):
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
        return {
            "Content-Encoding": None,
            "X-Drill-Secure": "TLSv1.3",
            "X-Upstream-Headers": "0.000",
            "X-Drill-Proxy": "0.003",
        }[name]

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

    monkeypatch.setattr(external, "raw_clock", lambda: clock.now)
    monkeypatch.setattr(
        external,
        "time",
        SimpleNamespace(sleep=sleep, process_time=lambda: 0, perf_counter=lambda: clock.now),
    )
    monkeypatch.setattr(external, "ThreadPoolExecutor", lambda **kwargs: nullcontext(Immediate()))
    monkeypatch.setattr(external, "ssl", Mock())
    monkeypatch.setattr(external, "Tunnel", Connection)
    return {"cert": "", "ids": ["old"] * 300, "headers": [{"Cookie": "private"}] * 300}, []


def test_two_minutes_and_reuse(inputs):
    config, clients = inputs
    report = external.exercise(config, clients, 2)
    assert report["overall"]["count"] == 11400
    assert report["scheduler_wake_ms"] == [[0, 0, 0, 0]] * 120
    assert len(report["scheduled_seconds"]["all"]) == 120
    assert report["connections"] == 300
    assert report["accept_encoding"] == "identity"
    assert report["catalog_terms"] is False
    sizes = report["response_bodies"]
    assert sizes["gzip_count"] == 0
    assert sizes["encoded_bytes"] == sizes["decoded_bytes"] > 0
    assert report["overall"]["proxy_headers_ms"] == [3, 3, 3, 3]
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


@pytest.mark.parametrize("scenario", ["s2", "s3"])
def test_reused_connections_have_separate_setup_and_unchanged_schedule(inputs, scenario):
    config, clients = inputs
    result = external.exercise(config, clients, 1, scenario, Mock(), preconnect=True)
    assert result["connection_mode"] == "preconnected"
    assert result["connection_setup_s"] == pytest.approx(299 / 60)
    assert result["elapsed_s"] == pytest.approx(
        299 / 60 if scenario == "s3" else 299 / 30 + 299 / 10
    )
    assert result["connections"] == 300
    assert all(client.closed for client in clients)
    sizes = {"create": 30, "activate": 30, "heartbeat": 10} if scenario == "s2" else {"result": 60}
    for kind, count in sizes.items():
        seconds = result["scheduled_seconds"][kind]
        assert len(seconds) == 300 // count
        assert all(s["count"] == count for s in seconds)


def test_reopened_connection_fails_preconnected_measurement(inputs, monkeypatch):
    config, clients = inputs
    original = Connection.request

    def reopen(self, method, path, *args):
        original(self, method, path, *args)
        if path.endswith("/result"):
            self.opens += 1

    monkeypatch.setattr(Connection, "request", reopen)
    with pytest.raises(RuntimeError, match="reopened"):
        external.exercise(config, clients, 1, "s3", Mock(), preconnect=True)
    assert all(client.closed for client in clients)


def test_pool_limit_checked_for_all_profiles():
    for scenario in ("s1", "s2", "s4"):
        external.check_pool({"db_pool_max": 3}, 3, scenario)
        with pytest.raises(RuntimeError):
            external.check_pool({"db_pool_max": 4}, 3, scenario)
    with pytest.raises(RuntimeError):
        external.check_pool({"db_pool_max": 2}, 2, "s3")


@pytest.mark.parametrize(
    "bad",
    [
        {"pool_min": 1},
        {"pool_max": 4},
        {"requests_num": 99},
        {"requests_errors": 1},
        {"requests_queued": 101},
        {"requests_wait_ms": -1},
        {"requests_wait_ms": None},
    ],
)
def test_burst_counters_must_cover_all_requests(bad):
    stats = {
        "pool_min": 2,
        "pool_max": 2,
        "requests_num": 100,
        "requests_errors": 0,
        "requests_queued": 98,
        "requests_wait_ms": 18000,
    }
    check = {"db_pool_max": 2, "service_pool": stats}
    external.check_pool(check, 2, "s3")
    stats.update(bad)
    with pytest.raises(RuntimeError):
        external.check_pool(check, 2, "s3")


def test_bad_limit_rejected_before_connection(monkeypatch):
    monkeypatch.setattr("sys.argv", ["load", "host", "--pool-max", "5"])
    with pytest.raises(SystemExit) as exc:
        external.main()
    assert exc.value.code == 2


@pytest.mark.parametrize("value", [None, "0.001, 0.002"])
def test_missing_or_duplicate_proxy_measurement_aborts_run(inputs, monkeypatch, value):
    config, clients = inputs
    original = Connection.getheader

    def getheader(self, name):
        return value if name == "X-Drill-Proxy" else original(self, name)

    monkeypatch.setattr(Connection, "getheader", getheader)
    with pytest.raises(ValueError, match="proxy timing"):
        external.exercise(config, clients, 1, "s3", Mock())
    assert all(c.closed for c in clients)


@pytest.mark.parametrize("finished", [0, 500])
def test_backlog_keeps_bounded_timings_without_passing_or_disclosing_requests(
    inputs, monkeypatch, capsys, finished
):
    config, clients = inputs

    class Stalled:
        count = 0

        def submit(self, action, *args):
            self.count += 1
            if self.count <= finished:
                return Immediate().submit(action, *args)
            return Future()

    monkeypatch.setattr(external, "ThreadPoolExecutor", lambda **kwargs: nullcontext(Stalled()))
    with pytest.raises(RuntimeError, match="Generator backlog"):
        external.exercise(config, clients, 1, "s1")
    captured = capsys.readouterr()
    assert not captured.out
    assert "private" not in captured.err and "/en/games" not in captured.err
    record = json.loads(captured.err.removeprefix("Generator backlog "))
    assert record["tick"] == 599
    assert record["jobs_at_check"] == 600 - finished
    assert record["completed_http"] == finished
    assert record["scheduler_lag_ms"] == record["last_ping_ms"] == 0
    if finished:
        assert record["recent_completed_http"]["count"] == finished
        assert record["recent_completed_http"]["proxy_headers_ms"] == [3, 3, 3, 3]
    else:
        assert record["recent_completed_http"] is None
    assert all(c.closed for c in clients)


def test_gzip_negotiation_counts_mixed_bodies_and_includes_decode_time(inputs, monkeypatch):
    config, clients = inputs
    request, read, header = Connection.request, Connection.read, Connection.getheader
    decoded = b"Drill 0" * 100
    encoded = gzip.compress(decoded)
    original = gzip.decompress

    def decompress(raw):
        external.time.sleep(0.002)
        return original(raw)

    def send(self, method, path, body=None, headers=None):
        if path != "/ping":
            assert headers["Accept-Encoding"] == "gzip"
        request(self, method, path, body, headers)

    def getheader(self, name):
        if name == "Content-Encoding" and self.path == "/en/games/":
            return "GZip"
        return header(self, name)

    monkeypatch.setattr(Connection, "request", send)
    monkeypatch.setattr(Connection, "getheader", getheader)
    monkeypatch.setattr(
        Connection, "read", lambda c: encoded if c.path == "/en/games/" else read(c)
    )
    monkeypatch.setattr(gzip, "decompress", decompress)
    result = external.exercise(config, clients, 1, gzip_enabled=True)
    assert result["accept_encoding"] == "gzip"
    assert result["overall"]["count"] == 5700
    assert result["by_kind"]["catalog"]["body_ms"] == [2, 2, 2, 2]
    sizes = result["response_bodies"]
    assert result["catalog_bodies"] == {
        "gzip_count": 3600,
        "encoded_bytes": 3600 * len(encoded),
        "decoded_bytes": 3600 * len(decoded),
    }
    assert sizes["encoded_bytes"] > result["catalog_bodies"]["encoded_bytes"]
    assert sizes["gzip_count"] == 3600
    assert sizes["decoded_bytes"] - sizes["encoded_bytes"] == 3600 * (len(decoded) - len(encoded))
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("body", [b"", b"private", gzip.compress(b"private")[:-3]])
def test_broken_compression_fails_closed(body):
    with pytest.raises(RuntimeError, match="^Invalid gzip response$"):
        external.decode_body(body, "gzip", True)


@pytest.mark.parametrize("coding,enabled", [("gzip", False), ("br", True), ("gzip, gzip", True)])
def test_unexpected_content_encoding_is_rejected(coding, enabled):
    with pytest.raises(RuntimeError, match="^Unexpected content encoding$"):
        external.decode_body(b"private", coding, enabled)


def catalog_with_filters():
    tags = "".join(
        f'<label><input type="checkbox" name="tag" value="{code}"\n >\n {name}\n</label>'
        for code, name in reversed(external.TAG_NAMES.items())
    )
    genres = "".join(
        f'<option value="genre_{name}" >Genre {i}</option>'
        for i, name in enumerate(("different_users", "second", "third"))
    )
    return f"Drill 0<select>{genres}</select>{tags}".encode()


@pytest.mark.parametrize("scenario", ["s1", "s4"])
def test_verify_every_catalog_with_filters(inputs, monkeypatch, scenario):
    config, clients = inputs
    body = gzip.compress(catalog_with_filters())
    original_read = Connection.read
    original_header = Connection.getheader
    verify = Mock(wraps=external.check_catalog_terms)

    def read(self):
        return body if self.path.endswith("/games/") else original_read(self)

    def header(self, name):
        if name == "Content-Encoding" and self.path.endswith("/games/"):
            return "gzip"
        return original_header(self, name)

    monkeypatch.setattr(Connection, "read", read)
    monkeypatch.setattr(Connection, "getheader", header)
    monkeypatch.setattr(external, "check_catalog_terms", verify)
    report = external.exercise(config, clients, 1, scenario, gzip_enabled=True, catalog_terms=True)
    assert report["catalog_terms"] is True
    assert verify.call_count == report["response_bodies"]["gzip_count"] == 3600


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"One device", b""),
        (b"Word games", b"es Word games"),
        (b'value="party"', b'value="words"'),
        (b"Genre 2", b"Genre 1"),
        (b"genre_second", b"genre_missing"),
        (b"Drill 0", b'Drill 0<input name="tag" value="skill">Skill</label>'),
    ],
)
def test_invalid_filters_fail_without_logging_response(before, after):
    with pytest.raises(RuntimeError, match="^Unexpected catalog filters$"):
        external.check_catalog_terms(catalog_with_filters().replace(before, after))


@pytest.mark.parametrize("scenario", ["s2", "s3"])
def test_reject_filters_without_catalog_traffic(monkeypatch, scenario):
    monkeypatch.setattr("sys.argv", ["load", "host", "--scenario", scenario, "--catalog-terms"])
    with pytest.raises(SystemExit) as exc:
        external.main()
    assert exc.value.code == 2


def test_scheduler_lag_is_measured_before_dispatch(inputs, monkeypatch):
    config, clients = inputs
    sleep = external.time.sleep
    ticks = 0

    def late_once(seconds):
        nonlocal ticks
        ticks += 1
        sleep(seconds + (0.25 if ticks == 60 else 0))

    monkeypatch.setattr(external.time, "sleep", late_once)
    result = external.exercise(config, clients, 1, "s4")
    wake = result["scheduler_wake_ms"]
    assert len(wake) == 60
    assert wake[0] == [0, 0, 250, 250]
    assert wake[1][-1] == pytest.approx(233.333)
    assert wake[2] == [0, 0, 0, 0]


def test_server_timing_end_to_end_and_missing_header(inputs, monkeypatch):
    config, clients = inputs
    original = Connection.getheader
    header = "4000:2000:50:1:3100:120:4:8"

    def timed(self, name):
        if name == "X-Drill-WSGI":
            return header
        if name == "X-Upstream-Headers":
            return "0.011"
        return original(self, name)

    monkeypatch.setattr(Connection, "getheader", timed)
    result = external.exercise(config, clients, 1, server_timing=True)
    assert result["server_timing"]
    assert result["worker_seconds"][0]["4"]["count"] == 95
    assert result["worker_seconds"][-1]["4"]["pool_outstanding"] == [8] * 4
    assert result["overall"]["outside_wsgi_ms"] == [7, 7, 7, 7]
    assert result["overall"]["pool_wait_ms"] == [3.1] * 4
    assert result["scheduled_seconds"]["all"][59]["sql_calls"] == [1] * 4
    assert result["by_kind"]["catalog"]["thread_cpu_ms"] == [2] * 4
    header = None
    with pytest.raises(ValueError, match="WSGI"):
        external.exercise(config, [], 1, server_timing=True)


def test_cpu_schedule_is_paired_with_results(inputs):
    from contextlib import contextmanager

    @contextmanager
    def monitor():
        result = {}
        yield 1234.5, result
        result.update(aligned=True)

    config, clients = inputs
    report = external.exercise(config, clients, 1, cpu_probe=monitor())
    assert report["cpu_timeline"] == {"aligned": True}
    assert report["scheduler_wake_ms"] == [[0, 0, 0, 0]] * 60
    assert report["overall"]["count"] == 5700
    assert report["elapsed_s"] == pytest.approx(60 - 1 / 60)


@pytest.mark.parametrize("scenario", ["s2", "s3"])
def test_fixed_schedules_reject_cpu_samples(monkeypatch, scenario):
    monkeypatch.setattr("sys.argv", ["load", "host", "--scenario", scenario, "--cpu-samples"])
    with pytest.raises(SystemExit) as exc:
        external.main()
    assert exc.value.code == 2
