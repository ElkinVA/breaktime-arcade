"""Guardrail for the room throttle telemetry wait value.

Telemetry must never change throttle behavior. Reading ``wait()`` is
best-effort: an unexpected failure yields ``retry_after=None`` instead of
raising out of ``allow_request``.
"""

from __future__ import annotations

from apps.rooms.api.throttling import _retry_after


class _Wait:
    def __init__(self, value: object) -> None:
        self.value = value

    def wait(self) -> object:
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


def test_retry_after_is_truncated_like_the_retry_after_header() -> None:
    assert _retry_after(_Wait(59.9)) == 59
    assert _retry_after(_Wait(60)) == 60
    assert _retry_after(_Wait(0)) == 0


def test_retry_after_is_none_for_missing_or_invalid_wait() -> None:
    assert _retry_after(_Wait(None)) is None
    assert _retry_after(_Wait("60")) is None
    assert _retry_after(object()) is None


def test_retry_after_guard_swallows_wait_errors() -> None:
    assert _retry_after(_Wait(AttributeError("no history"))) is None
    assert _retry_after(_Wait(KeyError("no key"))) is None
    assert _retry_after(_Wait(TypeError("bad history"))) is None
