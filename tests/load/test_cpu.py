"""Offline checks for CPU sampling. No SSH, Docker or real cgroups required."""

from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from . import cpu_monitor, cpu_probe


def test_read_cumulative_counters(tmp_path):
    (tmp_path / "cpu.stat").write_text(
        "usage_usec 2400000\nsystem_usec 500\nnr_periods 22\nnr_throttled 6\nthrottled_usec 76\n"
    )
    pressure = tmp_path / "cpu.pressure"
    pressure.write_text("some avg10=0.1 total=36\nfull avg10=0.0 total=15\n")
    first = cpu_probe.read_cpu(tmp_path)
    assert first == {
        "usage_usec": 2400000,
        "nr_periods": 22,
        "nr_throttled": 6,
        "throttled_usec": 76,
        "some_usec": 36,
        "full_usec": 15,
    }
    pressure.write_text("some total=76\nfull total=20\n")
    second = cpu_probe.read_cpu(tmp_path)
    assert cpu_probe.delta(first, second)["some_usec"] == 40
    with pytest.raises(RuntimeError, match="reset"):
        cpu_probe.delta(second, first)
    pressure.write_text("some total=1\n")
    with pytest.raises(RuntimeError, match="Invalid CPU"):
        cpu_probe.read_cpu(tmp_path)


def test_discovery_only_identifies_unique_fixture(monkeypatch):
    name = "ba-s4-" + "0" * 24
    image = "sha256:" + "1" * 64
    docker = Mock()
    monkeypatch.setattr(cpu_probe, "docker", docker)
    with pytest.raises(ValueError):
        cpu_probe.discover("staging", image)
    docker.assert_not_called()
    extra = f"/cache other 3 {name}"
    containers = [f"/{name} app 1 {name}", f"/db {image} 2 {name}", extra, extra]
    docker.side_effect = [["1", "2", "3", "4"], containers]
    monkeypatch.setattr(cpu_probe.Path, "read_text", lambda p: f"0::/temp/{p.parent.name}\n")
    groups = cpu_probe.discover(name, image)
    assert groups["db"].name == "2" and groups["app"].name == "1"
    assert docker.call_args_list[0].args[3] == "label=ba.s4=" + name
    docker.side_effect = [["1", "2", "3", "4"], containers + [f"/copy {image} 3 {name}"]]
    with pytest.raises(RuntimeError, match="Unexpected cgroup"):
        cpu_probe.discover(name, image)


def test_take_absolute_samples_and_reject_disconnect(monkeypatch):
    waits = []

    def select(_read, _write, _error, timeout):
        waits.append(round(timeout, 2))
        return [], [], []

    monkeypatch.setattr(cpu_probe, "select", SimpleNamespace(select=select))
    times = iter([10, 11, 11.05, 11.05, 12.01, 12.02, 12.02, 13.04, 13.045])
    monkeypatch.setattr(cpu_probe, "raw_clock", lambda: next(times))
    totals = iter([101, 3, 111, 8, 114, 42])
    monkeypatch.setattr(cpu_probe, "read_cpu", lambda folder: {"usage_usec": next(totals)})
    sample = cpu_probe.sample({"app": 1, "db": 2}, 11, 2)
    assert waits == [1, 0.95, 0.98]
    assert sample["first_read_ms"] == 50
    assert sample["seconds"] == [
        {
            "start_ms": 0,
            "end_ms": 1010,
            "read_ms": 10,
            "app": {"usage_usec": 10},
            "db": {"usage_usec": 5},
        },
        {
            "start_ms": 1010,
            "end_ms": 2040,
            "read_ms": 5,
            "app": {"usage_usec": 3},
            "db": {"usage_usec": 34},
        },
    ]
    monkeypatch.setattr(cpu_probe, "raw_clock", lambda: 10)
    monkeypatch.setattr(cpu_probe.select, "select", lambda *a: ([True], [], []))
    with pytest.raises(RuntimeError, match="interrupted"):
        cpu_probe.sample({}, 11, 2)


def test_min_rtt_sync(monkeypatch):
    times = iter([12, 12.2, 13, 13.04, 14, 14.1])
    monkeypatch.setattr(cpu_monitor, "raw_clock", lambda: next(times))
    proc = SimpleNamespace(stdin=StringIO(), stdout=StringIO("90.1\n73.02\n74.06\n"))
    assert cpu_monitor.synchronize(proc) == pytest.approx((0.04, 60))
    assert proc.stdin.getvalue() == "clock\n" * 3


@pytest.mark.parametrize(
    ("rtt", "drift", "late", "aligned"),
    [
        (0.04, 0.01, 4, True),
        (0.23, 0, 0, False),
        (0.01, 0.12, 0, False),
        (0.01, 0, 120, False),
    ],
)
def test_clock_quality(rtt, drift, late, aligned):
    result = {"first_read_ms": 1, "seconds": [{"start_ms": 0, "end_ms": 1000 + late, "read_ms": 2}]}
    measured = cpu_monitor.validate(result, 1, (0.03, 30), (rtt, 30 + drift))
    assert measured["aligned"] is aligned
    assert measured["max_sample_error_ms"] == late + 2
    assert "offset" not in measured
    with pytest.raises(RuntimeError, match="Incomplete"):
        cpu_monitor.validate(result, 2, (0, 0), (0, 0))
    result["seconds"][0]["end_ms"] = 0
    with pytest.raises(RuntimeError, match="Invalid CPU"):
        cpu_monitor.validate(result, 1, (0, 0), (0, 0))


def test_probe_protocol_does_not_expose_raw_clocks(monkeypatch):
    import json
    from contextlib import nullcontext

    samples = {
        "first_read_ms": 1,
        "seconds": [
            {"start_ms": i * 1000, "end_ms": (i + 1) * 1000, "read_ms": 1} for i in range(60)
        ],
    }
    proc = SimpleNamespace(
        stdin=StringIO(),
        stdout=StringIO("ready\ndone\n" + json.dumps(samples) + "\n"),
        wait=lambda: 0,
    )
    monkeypatch.setattr(cpu_monitor.subprocess, "Popen", lambda *a, **kw: nullcontext(proc))
    monkeypatch.setattr(cpu_monitor, "synchronize", lambda p: (0.02, 10000.25))
    monkeypatch.setattr(cpu_monitor, "raw_clock", lambda: 10)
    with cpu_monitor.observe("test", "fixture", "image", 1) as (start, result):
        assert start == 10.5
        assert not result
    assert proc.stdin.getvalue() == "10010.75\n"
    assert result["aligned"] and result["clock"] == "CLOCK_MONOTONIC_RAW"
    assert "10010.75" not in json.dumps(result)


def test_sampling_checks_early_wakeups(monkeypatch):
    times = iter([10, 10.99, 11, 11.02, 11.02, 12, 12.02])
    monkeypatch.setattr(cpu_probe, "raw_clock", lambda: next(times))
    wait = Mock(return_value=([], [], []))
    monkeypatch.setattr(cpu_probe, "select", SimpleNamespace(select=wait))
    monkeypatch.setattr(cpu_probe, "read_cpu", lambda folder: {"usage_usec": 1})
    result = cpu_probe.sample({"app": 1}, 11, 1)
    assert wait.call_count == 3
    assert result["seconds"][0]["start_ms"] == 0
