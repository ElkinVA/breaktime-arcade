from dataclasses import replace

import pytest

from .metrics import RATES, Sample, proxy_timing, report, summary, upstream_timing


def sample(kind="catalog", tick=0):
    return Sample(kind, tick, 0, 0.001, 0.003, 0.013, 0.017, 6, 8)


def test_components_and_nearest_rank():
    rows = [sample()] * 19 + [replace(sample(), finished=1.5)]
    metrics = summary(rows)
    assert metrics["total_ms"] == [17, 17, 1500, 1500]
    assert metrics["dispatch_ms"][1] == 1
    assert metrics["lock_ms"][1] == 2
    assert metrics["headers_ms"][1] == 10
    assert metrics["body_ms"][1] == 4
    assert metrics["upstream_headers_ms"][1] == 6
    assert metrics["over500"] == 1


@pytest.mark.parametrize(
    "values",
    [{"sent": -1}, {"headers": float("nan")}, {"upstream_ms": float("inf")}, {"kind": "unknown"}],
)
def test_invalid_sample(values):
    with pytest.raises(ValueError):
        replace(sample(), **values)


def s4_samples(minutes=1):
    return [
        sample(kind, tick)
        for kind, rate in RATES.items()
        for tick in range(0, minutes * 3600, 60 // rate)
    ]


def test_delayed_response_stays_in_original_window():
    rows = s4_samples(2)
    rows.append(replace(rows.pop(3599), finished=61))
    result = report(rows, 2)
    assert result["minutes"][0]["catalog"]["over500"] == 1
    assert result["minutes"][1]["catalog"]["over500"] == 0
    assert result["overall"]["count"] == 11400
    for kind, count in {**RATES, "all": 95}.items():
        seconds = result["scheduled_seconds"][kind]
        assert len(seconds) == 120
        assert all(second["count"] == count for second in seconds)
        assert seconds[59]["over500"] == int(kind in {"catalog", "all"})
        assert seconds[60]["over500"] == 0
    with pytest.raises(ValueError):
        report(rows[:-1], 2)
    with pytest.raises(ValueError):
        report([*rows[:-1], sample("api", 3599)], 2)


def test_upstream_retry_keeps_client_time_and_counts_attempts():
    ms, retries = upstream_timing("-, 0.047")
    assert (ms, retries) == (47, 1)
    assert upstream_timing("0.120, - : 0.007") == (7, 2)
    row = replace(sample(), headers=0.2, finished=0.3, upstream_ms=ms, retries=retries)
    stats = summary([row])
    assert stats["upstream_retries"] == 1
    assert stats["upstream_headers_ms"][1] == 47
    assert stats["total_ms"][1] == 300


@pytest.mark.parametrize(
    "value", [None, "", "-", "0.027, -", "bad, 0.025", "-0.002", "nan", "inf", "0.1,,0.2"]
)
def test_invalid_upstream_sequence(value):
    with pytest.raises(ValueError):
        upstream_timing(value)


@pytest.mark.parametrize(
    ("scenario", "field", "limit"),
    [
        ("s1", "through_headers_ms", 300),
        ("s1", "total_ms", 500),
        ("s2", "create", 250),
        ("s2", "activate", 200),
        ("s2", "heartbeat", 150),
        ("s3", "http_ms", 400),
        ("s3", "combined_ms", 400),
        ("s3", "service_ms", 400),
        ("s4", "total_ms", 500),
    ],
)
def test_threshold_includes_exact_limit(scenario, field, limit):
    from .metrics import meets_thresholds

    result = {
        "scenario": scenario,
        "overall": {"through_headers_ms": [0, 0], "total_ms": [0, 0]},
        "by_kind": {k: {"total_ms": [0, 0]} for k in ("create", "activate", "heartbeat")},
        "http_ms": [0, 0],
        "service_ms": [0, 0],
        "combined_ms": [0, 0],
    }
    if scenario == "s2":
        target = result["by_kind"][field]["total_ms"]
    elif scenario == "s3":
        target = result[field]
    else:
        target = result["overall"][field]
    target[1] = limit
    assert meets_thresholds(result)
    target[1] += 0.001
    assert not meets_thresholds(result)


def test_burst_combines_raw_samples_and_rejects_missing_values():
    from .metrics import burst_summary

    values = burst_summary([1] * 300, [10] * 90 + [500] * 10)
    assert values["combined_ms"][1] == 10
    assert values["service_ms"][1] == 500
    with pytest.raises(ValueError):
        burst_summary([1] * 300, [10] * 99)
    with pytest.raises(ValueError):
        burst_summary([1] * 300, [float("nan")] * 100)


def test_connection_time_stays_in_total_and_is_zero_for_reused_connection():
    row = replace(sample(), connect_ms=7)
    assert summary([row])["connect_ms"][1] == 7
    assert summary([row])["after_connect_ms"][1] == 3
    assert summary([row])["total_ms"][1] == 17
    assert summary([sample()])["connect_ms"][1] == 0
    with pytest.raises(ValueError):
        replace(row, connect_ms=15)


def test_duplicate_visitor_invalidates_fixed_schedule():
    rows = [sample("result", tick) for tick in range(300)]
    rows[-1] = rows[0]
    with pytest.raises(ValueError, match="Duplicated"):
        report(rows, 1, "s3")


def test_s4_slow_requests_match_original_samples():
    rows = s4_samples()
    rows[0] = replace(rows[0], finished=0.5)
    rows[1] = replace(rows[1], finished=0.501, connect_ms=4)
    activation = next(i for i, r in enumerate(rows) if r.kind == "activate" and r.tick == 0)
    rows[activation] = replace(rows[activation], finished=0.9, upstream_ms=8, retries=1)
    result = report(rows, 1)
    slow = result["slow_requests"]
    assert len(slow) == result["overall"]["over500"] == 2
    assert [(r["tick"], r["kind"]) for r in slow] == [(0, "activate"), (1, "catalog")]
    assert slow[0]["upstream_retries"] == 1
    assert slow[0]["upstream_headers_ms"] == 8
    assert slow[1] == {
        "kind": "catalog",
        "tick": 1,
        "total_ms": 501,
        "dispatch_ms": 1,
        "lock_ms": 2,
        "connect_ms": 4,
        "after_connect_ms": 6,
        "body_ms": 488,
        "proxy_headers_ms": 8,
        "upstream_headers_ms": 6,
        "upstream_retries": 0,
    }


@pytest.mark.parametrize(
    "value", [None, "", "-", "0.3", "0.100, 0.201", " 0.100", "-0.200", "9" * 400 + ".000"]
)
def test_proxy_requires_one_finite_duration(value):
    with pytest.raises(ValueError):
        proxy_timing(value)


def test_proxy_and_upstream_are_independent():
    assert proxy_timing("1.234") == 1234
    assert proxy_timing("0.000") == 0
    for bad in (-1, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            replace(sample(), proxy_ms=bad)


def test_s1_separates_startup_from_later_seconds_and_keeps_slow_pairs():
    rows = [sample(tick=i) for i in range(7200)]
    for i in range(4):
        rows[i] = replace(rows[i], headers=0.6, finished=0.61, proxy_ms=420)
    rows[3600] = replace(rows[3600], headers=1.2, finished=1.3, proxy_ms=50)
    result = report(rows[::-1], 2, "s1")
    seconds = result["scheduled_seconds"]["catalog"]
    assert len(seconds) == 120
    assert seconds[0]["proxy_headers_ms"][1] == 420
    assert seconds[1]["proxy_headers_ms"][1] == 8
    assert seconds[60]["over500"] == 1
    assert result["overall"]["over500"] == len(result["slow_requests"]) == 5
    assert result["slow_requests"][-1]["proxy_headers_ms"] == 50
    rows[-1] = rows[-2]
    with pytest.raises(ValueError, match="Duplicated"):
        report(rows, 2, "s1")


@pytest.mark.parametrize("scenario", ["s2", "s3"])
def test_fixed_schedules_retain_slow_http_pairs(scenario):
    kinds = ["result"] if scenario == "s3" else ["create", "activate", "heartbeat"]
    rows = [sample(kind, i) for i in range(300) for kind in kinds]
    rows[0] = replace(rows[0], finished=0.501, proxy_ms=7)
    result = report(rows, 1, scenario)
    assert len(result["slow_requests"]) == 1
    assert result["slow_requests"][0]["proxy_headers_ms"] == 7


@pytest.mark.parametrize("kind", RATES)
def test_s4_duplicate_does_not_replace_missing_request(kind):
    rows = s4_samples()
    first = next(i for i, row in enumerate(rows) if row.kind == kind)
    rows[first] = rows[first + 1]
    with pytest.raises(ValueError, match="duplicated S4"):
        report(rows, 1)


def test_wrong_tick_inside_one_second_and_late_dependent_response():
    rows = s4_samples()
    i = next(i for i, r in enumerate(rows) if r.kind == "activate" and r.tick == 48)
    rows[i] = replace(rows[i], finished=2.2)
    result = report(rows[::-1], 1)
    assert result["scheduled_seconds"]["activate"][0]["over500"] == 1
    assert result["scheduled_seconds"]["all"][1]["over500"] == 0
    rows[i] = replace(rows[i], tick=49)
    with pytest.raises(ValueError, match="Off-schedule"):
        report(rows, 1)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "-1:1:0:0:0:0",
        "1:1:0",
        "1:0:0:0,1:0:0:0:0:0",
        "2:0:3:1:1:1:1:0",
        "3:1:2:0:2:3:1:0",
        "1" * 11 + ":0:0:0:0:0:1:0",
        "1:1:0:0:0:0",
        "1:1:0:0:0:0:1:-1",
        "1:1:0:0:0:0:1:2,3",
    ],
)
def test_invalid_wsgi_sample(raw):
    from .metrics import WsgiTiming

    with pytest.raises(ValueError):
        WsgiTiming.parse(raw)


def test_paired_wsgi_residuals_and_incomplete_instrumentation():
    from .metrics import WsgiTiming, slow_requests

    a = replace(
        sample(), upstream_ms=20, finished=1, wsgi=WsgiTiming.parse("4000:1000:1200:4:500:680:2:3")
    )
    b = replace(sample(), upstream_ms=30, wsgi=WsgiTiming.parse("28000:21000:0:0:1600:400:2:3"))
    c = replace(sample(), upstream_ms=6, wsgi=WsgiTiming.parse("6333:1123:2210:2:0:1:2:3"))
    batch = summary([a, b, c])
    assert batch["outside_wsgi_ms"] == [2, 16, 16, 16]
    assert batch["pool_wait_ms"] == [0.5, 1.6, 1.6, 1.6]
    assert batch["worker_setup_ms"] == [0.4, 0.68, 0.68, 0.68]
    assert batch["sql_calls"] == [2, 4, 4, 4]
    assert batch["sql_execute_ms"] == [1.2, 2.21, 2.21, 2.21]
    assert batch["thread_cpu_ms"] == [1.123, 21, 21, 21]
    (slow,) = slow_requests([a, b, c])
    assert slow["outside_wsgi_ms"] == 16 and slow["wsgi_ms"] == 4
    with pytest.raises(ValueError, match="Incomplete WSGI"):
        summary([a, sample()])


def test_s4_worker_groups_keep_planned_second_and_final_attempt():
    from .metrics import WsgiTiming

    rows = s4_samples()
    assert "worker_seconds" not in report(rows, 1)
    first = WsgiTiming.parse("7000:1500:0:0:1100:120:1:0")
    next_worker = WsgiTiming.parse("9000:2000:0:0:600000:400:5:13")
    rows = [replace(row, wsgi=first) for row in rows]
    rows.append(replace(rows.pop(59), wsgi=next_worker, finished=1.5, retries=1))
    result = report(rows[::-1], 1)
    assert result["overall"]["upstream_retries"] == 1
    seconds = result["worker_seconds"]
    assert len(seconds) == 60
    assert seconds[0]["1"]["count"] == 94
    assert seconds[0]["1"]["thread_cpu_sum_ms"] == 141
    assert seconds[0]["5"] == {
        "count": 1,
        "by_kind": {"catalog": 1},
        "over500": 1,
        "pool_outstanding": [13] * 4,
        "pool_wait_ms": [600] * 4,
        "wsgi_ms": [9] * 4,
        "thread_cpu_sum_ms": 2,
    }
    assert seconds[1]["1"]["by_kind"] == RATES and "5" not in seconds[1]
    (slow,) = result["slow_requests"]
    assert (slow["tick"], slow["worker"], slow["pool_outstanding"]) == (59, 5, 13)
    assert "worker" not in result["overall"]


def test_worker_ordinal_is_positive():
    from .metrics import WsgiTiming

    with pytest.raises(ValueError, match="worker"):
        WsgiTiming.parse("1:1:0:0:1:1:0:1")
