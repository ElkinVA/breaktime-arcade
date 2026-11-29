"""Deterministic event-driven Live Room command-load replay (R-074 evidence).

The replay drives the real command throttle classes used by ``RoomCommandView``
and ``RoomLeaveView``: ``RoomSubjectRateThrottle`` with
``throttle_scope="rooms_command"`` and ``RoomCommandIpRateThrottle``. It models
one full 12-player room behind one shared client IP.

Commands are discrete game-driven events (``ready``, ``start``,
``reveal_ack``, ``advance_clue``, ``vote``), not a polling loop. Rates are read
from the live DRF settings ``rooms_command`` and ``rooms_command_ip``; a fake
clock keeps every event inside one 60-second window so the counts are
deterministic. The replay is DB-free: the subject key for an authenticated
fake user is ``user:<pk>``, so it measures the throttle decision path.

Run with visible evidence:

    python -m pytest tests/unit/test_room_command_throttle_load_replay.py -q -s

Profiles:

- ``round_phase_events``: one realistic round of phase/action commands.
- ``ip_boundary_events``: 100 commands/min/player = 1200/min aggregate, the
  exact shipped ``rooms_command_ip`` cap.
- ``subject_cap_envelope``: 120 commands/min/player = 1440/min aggregate, the
  per-player subject caps; this is where the IP bucket binds first.

No rate, permission, CSRF or fail-open policy is changed.
"""

from __future__ import annotations

import json
import logging
import math
import sys
import time
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.core.cache import caches
from django.test import override_settings
from redis.exceptions import RedisError
from rest_framework.throttling import SimpleRateThrottle  # type: ignore[import-untyped]

from apps.gameplay.api import throttling as gameplay_throttling
from apps.rooms.api.throttling import (
    THROTTLE_REJECTED_EVENT,
    RoomCommandIpRateThrottle,
    RoomSubjectRateThrottle,
)
from apps.rooms.api.views import RoomCommandView, RoomLeaveView

PLAYERS_PER_ROOM = 12
WINDOW_SECONDS = 60
CLIENT_IP = "203.0.113.10"
SECRET_USER_ID = 987654321
SECRET_SESSION_ID = "secret-session-id"
SECRET_GUEST_ID = "secret-guest-id"

type CommandEvent = tuple[float, int, str]

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}

IDENTITY_TOKENS = (
    CLIENT_IP,
    "user:",
    "anon:",
    "nosubject:",
    SECRET_SESSION_ID,
    SECRET_GUEST_ID,
    str(SECRET_USER_ID),
)


class _User:
    is_authenticated = True

    def __init__(self, pk: int) -> None:
        self.pk = pk


def _request(identity: int) -> SimpleNamespace:
    """Fake request carrying identities that must never reach output/logs."""
    return SimpleNamespace(
        user=_User(identity),
        META={"REMOTE_ADDR": CLIENT_IP},
        session={"id": SECRET_SESSION_ID},
        guest_id=SECRET_GUEST_ID,
    )


def _percentile_ms(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(fraction * len(ordered)) - 1))
    return ordered[index]


def _rate_per_minute(scope: str) -> int:
    rate = str(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope])
    amount, period = rate.split("/")
    assert period == "min", f"{scope} uses an unexpected period: {period}"
    return int(amount)


def _round_phase_events() -> list[CommandEvent]:
    """One full room's discrete ready/start/reveal/clue/vote events."""
    events: list[CommandEvent] = []
    for index in range(PLAYERS_PER_ROOM):
        events.append((index * 0.1, index, "ready"))
    events.append((2.0, 0, "start"))
    for index in range(PLAYERS_PER_ROOM):
        events.append((5.0 + index * 0.1, index, "reveal_ack"))
        events.append((15.0 + index * 0.1, index, "advance_clue"))
        events.append((30.0 + index * 0.1, index, "advance_clue"))
        events.append((45.0 + index * 0.1, index, "vote"))
    return sorted(events)


def _command_envelope(commands_per_player: int, command: str) -> list[CommandEvent]:
    """Synthetic command events spread across one 60-second window.

    Each tuple is a discrete command event, not a poll of room state. The
    envelope is a stress profile used to place the aggregate offered rate at
    the IP boundary or at the per-player subject caps.
    """
    interval = WINDOW_SECONDS / commands_per_player
    return sorted(
        (index * 0.01 + step * interval, index, command)
        for index in range(PLAYERS_PER_ROOM)
        for step in range(commands_per_player)
    )


def _replay(
    profile: str,
    events: list[CommandEvent],
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, int | str]:
    """Drive both real command throttle layers over the event stream."""
    clock = [0.0]
    monkeypatch.setattr(SimpleRateThrottle, "timer", staticmethod(lambda: clock[0]))
    caches["throttle"].clear()
    view = SimpleNamespace(throttle_scope="rooms_command")
    ip_throttle = RoomCommandIpRateThrottle()
    subjects = [RoomSubjectRateThrottle() for _ in range(PLAYERS_PER_ROOM)]

    offered = len(events)
    allowed = 0
    subject_denied = 0
    ip_denied = 0
    latencies: list[float] = []
    started = time.perf_counter()
    for at, index, _command in events:
        clock[0] = at
        request = _request(SECRET_USER_ID + index)
        decision_started = time.perf_counter()
        # DRF evaluates every throttle layer, so both buckets see each event.
        subject_ok = subjects[index].allow_request(request, view)
        ip_ok = ip_throttle.allow_request(request, view)
        latencies.append((time.perf_counter() - decision_started) * 1000)
        if not subject_ok:
            subject_denied += 1
        if not ip_ok:
            ip_denied += 1
        if subject_ok and ip_ok:
            allowed += 1
    elapsed_ms = (time.perf_counter() - started) * 1000

    p50_ms = _percentile_ms(latencies, 0.50)
    p95_ms = _percentile_ms(latencies, 0.95)
    summary = (
        f"replay profile={profile} players={PLAYERS_PER_ROOM} "
        f"offered={offered} allowed={allowed} "
        f"subject_429={subject_denied} ip_429={ip_denied} "
        f"p50_us={p50_ms * 1000:.1f} p95_us={p95_ms * 1000:.1f} "
        f"elapsed_ms={elapsed_ms:.1f}"
    )
    sys.stdout.write(summary + "\n")
    return {
        "profile": profile,
        "offered": offered,
        "allowed": allowed,
        "subject_429": subject_denied,
        "ip_429": ip_denied,
        "summary": summary,
    }


def test_command_rates_are_read_from_minute_settings() -> None:
    subject_rate = _rate_per_minute("rooms_command")
    ip_rate = _rate_per_minute("rooms_command_ip")
    subject_envelope = PLAYERS_PER_ROOM * subject_rate

    sys.stdout.write(
        f"command_rates rooms_command={subject_rate}/min "
        f"rooms_command_ip={ip_rate}/min "
        f"subject_envelope={subject_envelope}/min "
        f"ip_binds_before_subject_caps={subject_envelope > ip_rate}\n"
    )
    assert subject_rate > 0
    assert ip_rate > 0
    # Shipped config: 12 x 120/min = 1440/min subject envelope > 1200/min IP.
    assert subject_envelope > ip_rate


def test_replay_uses_the_real_room_command_view_wiring() -> None:
    for view in (RoomCommandView, RoomLeaveView):
        assert view.throttle_scope == "rooms_command"
        assert view.throttle_classes == [
            RoomSubjectRateThrottle,
            RoomCommandIpRateThrottle,
        ]


@pytest.mark.parametrize(
    ("profile", "events", "expected_offered"),
    [
        ("round_phase_events", _round_phase_events(), 61),
        ("ip_boundary_events", _command_envelope(100, "advance_clue"), 1200),
    ],
)
@override_settings(CACHES=LOCMEM_CACHES)
def test_event_profiles_within_the_ip_bucket_are_all_allowed(
    profile: str,
    events: list[CommandEvent],
    expected_offered: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _replay(profile, events, monkeypatch)
    expected_ip_429 = max(0, expected_offered - _rate_per_minute("rooms_command_ip"))

    assert result["offered"] == expected_offered
    assert result["subject_429"] == 0
    assert result["ip_429"] == expected_ip_429
    assert result["allowed"] == expected_offered - expected_ip_429


@override_settings(CACHES=LOCMEM_CACHES)
def test_subject_cap_envelope_is_shadowed_by_the_ip_bucket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject_rate = _rate_per_minute("rooms_command")
    ip_rate = _rate_per_minute("rooms_command_ip")
    result = _replay(
        "subject_cap_envelope",
        _command_envelope(subject_rate, "advance_clue"),
        monkeypatch,
    )

    expected_offered = PLAYERS_PER_ROOM * subject_rate
    expected_ip_429 = max(0, expected_offered - ip_rate)
    assert result["offered"] == expected_offered
    # Each subject stays exactly at its own cap, so the subject layer never
    # denies; every denial comes from the shared IP bucket.
    assert result["subject_429"] == 0
    assert result["ip_429"] == expected_ip_429
    assert result["allowed"] == expected_offered - expected_ip_429
    # Shipped config: the IP bucket binds (240/min) before the 12 x 120 caps.
    assert expected_offered > ip_rate
    assert expected_ip_429 > 0


@override_settings(CACHES=LOCMEM_CACHES)
def test_subject_command_throttle_denies_above_its_configured_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject_rate = _rate_per_minute("rooms_command")
    clock = [0.0]
    monkeypatch.setattr(SimpleRateThrottle, "timer", staticmethod(lambda: clock[0]))
    caches["throttle"].clear()
    throttle = RoomSubjectRateThrottle()
    view = SimpleNamespace(throttle_scope="rooms_command")
    interval = WINDOW_SECONDS / (subject_rate + 1)

    results = []
    for step in range(subject_rate + 1):
        clock[0] = step * interval
        results.append(throttle.allow_request(_request(1), view))

    assert results[:subject_rate] == [True] * subject_rate
    assert results[subject_rate] is False


@override_settings(CACHES=LOCMEM_CACHES)
def test_replay_output_and_telemetry_emit_no_identity_or_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="apps.rooms")
    subject_rate = _rate_per_minute("rooms_command")
    result = _replay(
        "subject_cap_envelope",
        _command_envelope(subject_rate, "advance_clue"),
        monkeypatch,
    )

    assert result["ip_429"] > 0
    summary = str(result["summary"])
    events = [
        record
        for record in caplog.records
        if getattr(record, "event", None) == THROTTLE_REJECTED_EVENT
    ]
    assert len(events) == 1
    record = events[0]
    assert record.scope == "rooms_command_ip"
    assert record.layer == "ip"
    serialized = json.dumps(record.__dict__, default=str)

    for token in IDENTITY_TOKENS:
        assert token not in serialized
        assert token not in summary
    for key in (
        "client_ip",
        "ip",
        "user_id",
        "session_id",
        "guest_id",
        "ident",
        "identity_hash",
        "retry_after",
    ):
        assert key not in record.__dict__


def test_command_throttle_fail_open_policy_is_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_cache(self: object) -> object:
        raise RedisError("throttle cache unavailable")

    monkeypatch.setattr(
        gameplay_throttling.ThrottleCacheMixin,
        "cache",
        property(failing_cache),
    )
    view = SimpleNamespace(throttle_scope="rooms_command")
    request = _request(SECRET_USER_ID)

    assert RoomSubjectRateThrottle().allow_request(request, view) is True
    assert RoomCommandIpRateThrottle().allow_request(request, view) is True
