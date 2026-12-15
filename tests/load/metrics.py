"""Closed S4 drill. Clock values are local monotonic seconds unless suffixed by ms."""

import re
from collections import Counter
from dataclasses import dataclass
from math import ceil, isfinite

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
    retries: int = 0

    def __post_init__(self):
        times = self.due, self.dispatched, self.sent, self.headers, self.finished
        if not all(map(isfinite, times)) or sorted(times) != list(times):
            raise ValueError("Invalid client timeline")
        if self.kind not in RATES or not isfinite(self.upstream_ms) or self.upstream_ms < 0:
            raise ValueError("Invalid upstream sample")


def summary(rows: list[Sample]):
    if not rows:
        raise ValueError("Empty window")
    total = [(r.finished - r.due) * 1000 for r in rows]
    result = {"count": len(rows), "over500": sum(ms > 500 for ms in total)}
    result["upstream_retries"] = sum(r.retries for r in rows)
    for label, values in [
        ("total", total),
        ("dispatch", [(r.dispatched - r.due) * 1000 for r in rows]),
        ("lock", [(r.sent - r.dispatched) * 1000 for r in rows]),
        ("headers", [(r.headers - r.sent) * 1000 for r in rows]),
        ("body", [(r.finished - r.headers) * 1000 for r in rows]),
        ("upstream_headers", [r.upstream_ms for r in rows]),
    ]:
        values.sort()
        result[label + "_ms"] = [
            round(values[ceil(q * len(values)) - 1], 3) for q in (0.5, 0.95, 0.99, 1)
        ]
    return result


def report(rows: list[Sample], minutes: int):
    """Attribute dependent requests to the scheduled tick of their parent operation."""
    if not 1 <= minutes <= 30:
        raise ValueError("Invalid duration")
    windows = [[] for _ in range(minutes)]
    for r in rows:
        if not 0 <= r.tick < minutes * 3600:
            raise ValueError("Invalid tick")
        windows[r.tick // 3600].append(r)
    expected = {kind: rate * 60 for kind, rate in RATES.items()}
    for batch in windows:
        if Counter(r.kind for r in batch) != expected:
            raise ValueError("Incomplete S4 minute")
    return {
        "quantiles": ["p50", "p95", "p99", "max"],
        "overall": summary(rows),
        "by_kind": {k: summary([r for r in rows if r.kind == k]) for k in RATES},
        "minutes": [
            {"all": summary(batch), "catalog": summary([r for r in batch if r.kind == "catalog"])}
            for batch in windows
        ],
    }
