"""Closed load drills. Clock values are local monotonic seconds unless suffixed by ms."""

import re
from collections import Counter
from dataclasses import dataclass
from math import ceil, isfinite
from typing import Self

RATES = {"catalog": 60, "api": 10, "heartbeat": 10, "result": 5, "create": 5, "activate": 5}


def upstream_timing(value: str | None) -> tuple[float, int]:
    """Return final upstream header latency and number of earlier attempts."""
    attempts = re.split(r"\s*[:,]\s*", (value or "").strip())
    for i, part in enumerate(attempts):
        if part == "-" and i < len(attempts) - 1:
            continue
        if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", part) or not isfinite(float(part) * 1000):
            raise ValueError("Missing or invalid upstream timing")
    return float(attempts[-1]) * 1000, len(attempts) - 1


def proxy_timing(value: str | None) -> float:
    """Parse one Nginx request duration at response header generation."""
    if not value or not re.fullmatch(r"[0-9]+[.][0-9]{3}", value):
        raise ValueError("Missing or invalid proxy timing")
    ms = float(value) * 1000
    if not isfinite(ms):
        raise ValueError("Invalid proxy timing")
    return ms


@dataclass(frozen=True, slots=True)
class WsgiTiming:
    wall_us: int
    cpu_us: int
    sql_us: int
    calls: int
    pool_wait_us: int
    setup_us: int
    worker: int
    earlier: int

    @classmethod
    def parse(cls, raw: str | None) -> Self:
        if not raw or not re.fullmatch(r"[0-9]{1,10}(?::[0-9]{1,10}){7}", raw):
            raise ValueError("Missing or invalid WSGI timing")
        timing = cls(*map(int, raw.split(":")))
        if not timing.worker:
            raise ValueError("Invalid worker number")
        if timing.sql_us > timing.wall_us or (not timing.calls and timing.sql_us):
            raise ValueError("Inconsistent SQL timing")
        return timing

    def measurements(self, upstream_ms: float):
        return {
            "wsgi_ms": self.wall_us / 1000,
            "pool_wait_ms": self.pool_wait_us / 1000,
            "worker_setup_ms": self.setup_us / 1000,
            "thread_cpu_ms": self.cpu_us / 1000,
            "sql_execute_ms": self.sql_us / 1000,
            "sql_calls": self.calls,
            "pool_outstanding": self.earlier,
            # Paired durations, not a difference of independently ranked samples.
            "outside_wsgi_ms": round(max(0.0, upstream_ms - self.wall_us / 1000), 3),
        }


@dataclass(frozen=True, slots=True)
class Sample:
    kind: str
    tick: int
    due: float
    dispatched: float
    sent: float
    headers: float
    finished: float
    upstream_ms: float
    proxy_ms: float
    retries: int = 0
    connect_ms: float = 0.0
    wsgi: WsgiTiming | None = None

    def __post_init__(self):
        times = self.due, self.dispatched, self.sent, self.headers, self.finished
        if not all(map(isfinite, times)) or sorted(times) != list(times):
            raise ValueError("Invalid client timeline")
        if not 0 <= self.connect_ms <= (self.headers - self.sent) * 1000:
            raise ValueError("Invalid connection duration")
        if not isfinite(self.proxy_ms) or self.proxy_ms < 0:
            raise ValueError("Invalid proxy sample")
        if self.kind not in RATES or not isfinite(self.upstream_ms) or self.upstream_ms < 0:
            raise ValueError("Invalid upstream sample")


def quantiles(values: list[float]) -> list[float]:
    """Nearest-rank p50, p95, p99 and max for a non-empty timing sample."""
    ordered = sorted(values)
    return [round(ordered[ceil(q * len(ordered)) - 1], 3) for q in (0.5, 0.95, 0.99, 1)]


def summary(rows: list[Sample]):
    if not rows:
        raise ValueError("Empty window")
    total = [(r.finished - r.due) * 1000 for r in rows]
    result = {"count": len(rows), "over500": sum(ms > 500 for ms in total)}
    result["upstream_retries"] = sum(r.retries for r in rows)
    for label, values in [
        ("total", total),
        ("through_headers", [(r.headers - r.due) * 1000 for r in rows]),
        ("dispatch", [(r.dispatched - r.due) * 1000 for r in rows]),
        ("lock", [(r.sent - r.dispatched) * 1000 for r in rows]),
        ("connect", [r.connect_ms for r in rows]),
        ("after_connect", [(r.headers - r.sent) * 1000 - r.connect_ms for r in rows]),
        ("headers", [(r.headers - r.sent) * 1000 for r in rows]),
        ("body", [(r.finished - r.headers) * 1000 for r in rows]),
        ("proxy_headers", [r.proxy_ms for r in rows]),
        ("upstream_headers", [r.upstream_ms for r in rows]),
    ]:
        result[label + "_ms"] = quantiles(values)
    timed = [r.wsgi.measurements(r.upstream_ms) for r in rows if r.wsgi is not None]
    if timed:
        if len(timed) != len(rows):
            raise ValueError("Incomplete WSGI timing")
        for key in timed[0]:
            result[key] = quantiles([t[key] for t in timed])
    return result


def slow_requests(rows: list[Sample]):
    """Preserve paired timings without request data or absolute timestamps."""
    slow = [r for r in rows if (r.finished - r.due) * 1000 > 500]
    return [
        {
            "kind": r.kind,
            "tick": r.tick,
            "total_ms": round((r.finished - r.due) * 1000, 3),
            "dispatch_ms": round((r.dispatched - r.due) * 1000, 3),
            "lock_ms": round((r.sent - r.dispatched) * 1000, 3),
            "connect_ms": round(r.connect_ms, 3),
            "after_connect_ms": round((r.headers - r.sent) * 1000 - r.connect_ms, 3),
            "body_ms": round((r.finished - r.headers) * 1000, 3),
            "proxy_headers_ms": round(r.proxy_ms, 3),
            "upstream_headers_ms": round(r.upstream_ms, 3),
            "upstream_retries": r.retries,
            **({"worker": r.wsgi.worker} if r.wsgi else {}),
            **(r.wsgi.measurements(r.upstream_ms) if r.wsgi else {}),
        }
        for r in sorted(slow, key=lambda row: (row.tick, row.kind))
    ]


def _workers(rows: list[Sample]):
    """Group final attempts by Gunicorn spawn ordinal within one scheduled second."""
    groups: dict[int, list[Sample]] = {}
    for row in rows:
        if row.wsgi is None:
            raise ValueError("Incomplete WSGI timing")
        groups.setdefault(row.wsgi.worker, []).append(row)
    result = {}
    for worker, batch in sorted(groups.items()):
        timings = [r.wsgi for r in batch if r.wsgi is not None]
        result[str(worker)] = {
            "count": len(batch),
            "by_kind": dict(Counter(r.kind for r in batch)),
            "over500": sum((r.finished - r.due) * 1000 > 500 for r in batch),
            "pool_outstanding": quantiles([t.earlier for t in timings]),
            "pool_wait_ms": quantiles([t.pool_wait_us / 1000 for t in timings]),
            "wsgi_ms": quantiles([t.wall_us / 1000 for t in timings]),
            "thread_cpu_sum_ms": sum(t.cpu_us for t in timings) / 1000,
        }
    return result


def report(rows: list[Sample], minutes: int, scenario: str = "s4"):
    """Attribute dependent requests to the scheduled tick of their parent operation."""
    if not 1 <= minutes <= 30:
        raise ValueError("Invalid duration")
    if scenario not in {"s1", "s2", "s3", "s4"} or (scenario in {"s2", "s3"} and minutes != 1):
        raise ValueError("Invalid scenario or duration")
    windows = [[] for _ in range(minutes)]
    for r in rows:
        if type(r.tick) is not int or not 0 <= r.tick < minutes * 3600:
            raise ValueError("Invalid tick")
        windows[r.tick // 3600].append(r)
    expected = {kind: rate * 60 for kind, rate in RATES.items()}
    if scenario == "s1":
        expected = {"catalog": 3600}
    elif scenario == "s2":
        expected = {"create": 300, "activate": 300, "heartbeat": 300}
    elif scenario == "s3":
        expected = {"result": 300}
    for batch in windows:
        if Counter(r.kind for r in batch) != expected:
            raise ValueError("Incomplete load profile")
    per_second = {}
    worker_seconds = []
    if scenario == "s4":
        # All six request types share one 60 Hz clock. Responses arrive out of
        # order, and a duplicate could otherwise mask a missed request.
        seconds = minutes * 60
        grouped = {kind: [[] for _ in range(seconds)] for kind in RATES}
        seen = {kind: bytearray(rate * seconds) for kind, rate in RATES.items()}
        for row in rows:
            slot, remainder = divmod(row.tick, 60 // RATES[row.kind])
            slots = seen[row.kind]
            if remainder or slots[slot]:
                raise ValueError("Off-schedule or duplicated S4 request")
            slots[slot] = 1
            grouped[row.kind][row.tick // 60].append(row)
        for kind, batches in grouped.items():
            per_second[kind] = [summary(batch) for batch in batches]
        per_second["all"] = []
        for groups in zip(*grouped.values(), strict=True):
            batch = [row for group in groups for row in group]
            per_second["all"].append(summary(batch))
            if rows[0].wsgi is not None:
                worker_seconds.append(_workers(batch))
    else:
        for kind in expected:
            rate = {"catalog": 60, "create": 30, "activate": 30, "heartbeat": 10, "result": 60}[
                kind
            ]
            ordered = sorted((r for r in rows if r.kind == kind), key=lambda r: r.tick)
            count = minutes * 3600 if scenario == "s1" else 300
            if [r.tick for r in ordered] != list(range(count)):
                raise ValueError("Duplicated or missing visitor in fixed schedule")
            per_second[kind] = [summary(ordered[i : i + rate]) for i in range(0, count, rate)]
    return {
        "scheduled_seconds": per_second,
        **({"worker_seconds": worker_seconds} if worker_seconds else {}),
        "slow_requests": slow_requests(rows),
        "scenario": scenario,
        "quantiles": ["p50", "p95", "p99", "max"],
        "overall": summary(rows),
        "by_kind": {k: summary([r for r in rows if r.kind == k]) for k in expected},
        "minutes": [
            {"all": summary(batch), "catalog": summary([r for r in batch if r.kind == "catalog"])}
            for batch in windows
        ]
        if scenario in {"s1", "s4"}
        else [],
    }


def meets_thresholds(result):
    """Apply Appendix G limits. S1 counts the complete headers as an upper bound on TTFB."""
    scenario = result["scenario"]
    if scenario == "s1":
        return (
            result["overall"]["through_headers_ms"][1] <= 300
            and result["overall"]["total_ms"][1] <= 500
        )
    if scenario == "s2":
        return all(
            result["by_kind"][kind]["total_ms"][1] <= limit
            for kind, limit in (("create", 250), ("activate", 200), ("heartbeat", 150))
        )
    if scenario == "s3":
        return all(result[k][1] <= 400 for k in ("http_ms", "service_ms", "combined_ms"))
    if scenario == "s4":
        return result["overall"]["total_ms"][1] <= 500
    raise ValueError("Unknown scenario")


def burst_summary(http, service):
    if len(http) != 300 or len(service) != 100:
        raise ValueError("Incomplete S3 sample")
    joined = http + service
    if not all(isfinite(t) and t >= 0 for t in joined):
        raise ValueError("Invalid result timing")

    return {
        "http_ms": quantiles(http),
        "service_ms": quantiles(service),
        "combined_ms": quantiles(joined),
    }
