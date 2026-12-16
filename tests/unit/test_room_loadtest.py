"""Guardrails for the dev-only Live Room load diagnostic."""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings


def test_room_loadtest_is_refused_when_debug_is_off() -> None:
    with override_settings(DEBUG=False), pytest.raises(CommandError, match="dev-only"):
        call_command("room_loadtest")


@pytest.mark.parametrize("role", ["reader", "command", "sampler"])
@pytest.mark.parametrize("failure", [False, True])
def test_release_before_client_pause(monkeypatch, role, failure):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from uuid import uuid4

    from apps.rooms.management.commands import room_loadtest as mod

    closed = []
    waits = []
    pool = MagicMock()
    pool.close_all.side_effect = lambda: closed.append(True)
    db = MagicMock()
    pool.__getitem__.return_value = db
    db.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
    if failure:
        db.cursor.side_effect = RuntimeError
    monkeypatch.setattr(mod, "connection", db)
    monkeypatch.setattr(mod, "connections", pool)
    monkeypatch.setattr(mod, "_read_once", lambda *_: (1, 1))
    command = MagicMock(side_effect=RuntimeError if failure else None)
    monkeypatch.setattr(mod, "execute_command", command)

    def pause(seconds):
        assert closed
        waits.append(seconds)

    times = iter([0, 0, 1, 1])
    monkeypatch.setattr(
        mod,
        "time",
        SimpleNamespace(monotonic=lambda: next(times, 1), sleep=pause, perf_counter=lambda: 0),
    )
    user = SimpleNamespace(pk=uuid4())
    room = mod.ActiveRoom(uuid4(), [user, user], "test")
    errors = []
    if role == "reader":
        mod.Command._poll_worker(room.room_id, user, 0.25, 1200, mod.Metrics(errors=errors))
    elif role == "command":
        mod.Command._command_worker(room, 0.25, [], errors)
    else:
        mod.Command._lock_sampler(0.25, [], errors)
    assert waits == [0.25]
    assert errors == (["RuntimeError"] if failure else [])
