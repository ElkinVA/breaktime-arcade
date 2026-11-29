"""Deterministic 1/2/3/4 full-room Live Room polling replay (R-074 evidence).

The replay drives the real ``RoomSubjectRateThrottle`` and
``RoomReadIpRateThrottle`` with a fake clock and the shipped 1200 ms polling
interval, one shared client IP, and 12 players per room. It is deliberately
DB-free: the subject key for an authenticated fake user is ``user:<pk>``, so
the replay measures the throttle decision path rather than PostgreSQL/HTTP.

Run with visible evidence:

    python -m pytest tests/unit/test_room_throttle_load_replay.py -q -s

Each scenario prints request counts, denied counts and p50/p95 decision
latency plus wall-clock elapsed time. The counts are deterministic; the
latency numbers depend on hardware/env and are diagnostic only.
"""

from __future__ import annotations

import math
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.core.cache import caches
from django.test import override_settings
from rest_framework.throttling import SimpleRateThrottle  # type: ignore[import-untyped]

from apps.rooms.api.throttling import RoomReadIpRateThrottle, RoomSubjectRateThrottle

PLAYERS_PER_ROOM = 12
POLL_INTERVAL_MS = 1200
POLL_INTERVAL_SECONDS = POLL_INTERVAL_MS / 1000
POLLS_PER_PLAYER = 50  # 60 s / 1.2 s; the steady-state shipped cadence
WINDOW_SECONDS = 60
CLIENT_IP = "203.0.113.10"
ROOT = Path(__file__).resolve().parents[2]
CARTRIDGE = ROOT / "games-src" / "whos_undercover_live" / "js" / "live.js"

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


class _User:
    is_authenticated = True

    def __init__(self, pk: int) -> None:
        self.pk = pk


def _percentile_ms(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(fraction * len(ordered)) - 1))
    return ordered[index]


def _read_ip_limit_per_minute() -> int:
    rate = str(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["rooms_read_ip"])
    amount, period = rate.split("/")
    assert period == "min", f"rooms_read_ip uses an unexpected period: {period}"
    return int(amount)


def _replay(
    rooms: int,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, float | int]:
    clock = [0.0]
    monkeypatch.setattr(SimpleRateThrottle, "timer", staticmethod(lambda: clock[0]))
    caches["throttle"].clear()
    view = SimpleNamespace(throttle_scope="rooms_read")
    ip_throttle = RoomReadIpRateThrottle()
    players = rooms * PLAYERS_PER_ROOM
    subjects = [RoomSubjectRateThrottle() for _ in range(players)]
    events = sorted(
        (index * 0.02 + poll * POLL_INTERVAL_SECONDS, index)
        for index in range(players)
        for poll in range(POLLS_PER_PLAYER)
    )

    subject_denied = 0
    ip_denied = 0
    latencies: list[float] = []
    started = time.perf_counter()
    for at, index in events:
        clock[0] = at
        request = SimpleNamespace(
            user=_User(index + 1),
            META={"REMOTE_ADDR": CLIENT_IP},
        )
        decision_started = time.perf_counter()
        subject_ok = subjects[index].allow_request(request, view)
        ip_ok = ip_throttle.allow_request(request, view)
        latencies.append((time.perf_counter() - decision_started) * 1000)
        if not subject_ok:
            subject_denied += 1
        if not ip_ok:
            ip_denied += 1
    elapsed_ms = (time.perf_counter() - started) * 1000

    requests = len(events)
    # Subject use is 50/min/player (< rooms_read 180/min), so any denial in
    # this scenario is IP-layer and therefore a false 429 for legitimate traffic.
    false_429 = ip_denied
    p50_ms = _percentile_ms(latencies, 0.50)
    p95_ms = _percentile_ms(latencies, 0.95)
    sys.stdout.write(
        "replay "
        f"rooms={rooms} players={players} interval_ms={POLL_INTERVAL_MS} "
        f"window_s={WINDOW_SECONDS} requests={requests} "
        f"allowed={requests - false_429} false_429={false_429} "
        f"subject_429={subject_denied} ip_429={ip_denied} "
        f"p50_us={p50_ms * 1000:.1f} p95_us={p95_ms * 1000:.1f} "
        f"elapsed_ms={elapsed_ms:.1f}\n"
    )
    return {
        "rooms": rooms,
        "players": players,
        "requests": requests,
        "allowed": requests - false_429,
        "false_429": false_429,
        "subject_429": subject_denied,
        "ip_429": ip_denied,
        "p50_ms": p50_ms,
        "p95_ms": p95_ms,
        "elapsed_ms": elapsed_ms,
    }


def test_replay_uses_the_shipped_polling_interval() -> None:
    source = CARTRIDGE.read_text(encoding="utf-8")
    match = re.search(r"const ROOM_POLL_MS = (\d+);", source)
    assert match is not None
    assert int(match.group(1)) == POLL_INTERVAL_MS


@pytest.mark.parametrize("rooms", [1, 2, 3, 4])
@override_settings(CACHES=LOCMEM_CACHES)
def test_full_rooms_behind_one_ip_replay(
    rooms: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _replay(rooms, monkeypatch)

    requests = rooms * PLAYERS_PER_ROOM * POLLS_PER_PLAYER
    expected_false_429 = max(0, requests - _read_ip_limit_per_minute())
    assert result["requests"] == requests
    assert result["subject_429"] == 0
    assert result["false_429"] == expected_false_429
    assert result["allowed"] + result["false_429"] == requests
