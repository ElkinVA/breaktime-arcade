from dataclasses import replace

import pytest

from .metrics import RATES, Sample, report, summary, upstream_timing


def sample(kind="catalog", tick=0):
    return Sample(kind, tick, 0, 0.001, 0.003, 0.013, 0.017, 6)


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


def test_delayed_response_stays_in_original_window():
    rows = [
        sample(kind, tick)
        for tick in (3599, 3600)
        for kind, rate in RATES.items()
        for _ in range(rate * 60)
    ]
    rows.append(replace(rows.pop(0), finished=61))
    result = report(rows, 2)
    assert result["minutes"][0]["catalog"]["over500"] == 1
    assert result["minutes"][1]["catalog"]["over500"] == 0
    assert result["overall"]["count"] == 11400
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
