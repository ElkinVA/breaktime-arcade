"""Construct diagnostic envelopes from code metadata, never from request data."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sentry_sdk.envelope import Envelope, Item, PayloadRef
from sentry_sdk.transport import HttpTransport

_CODE = re.compile(r"[a-zA-Z_]\w{0,79}(?:\.[a-zA-Z_]\w{0,79}){0,10}", re.ASCII)


def _code(value: object, fallback: str) -> str:
    return value if isinstance(value, str) and _CODE.fullmatch(value) else fallback


def _frames(stack: Any) -> list[dict[str, Any]]:
    frames = stack.get("frames") if isinstance(stack, dict) else None
    result = []
    for frame in frames if isinstance(frames, list) else []:
        if not isinstance(frame, dict):
            continue
        module = _code(frame.get("module"), "")
        line = frame.get("lineno")
        if module.startswith(("apps.", "config.")) and type(line) is int:
            result.append(
                {
                    "filename": module.replace(".", "/") + ".py",
                    "function": _code(frame.get("function"), "unknown"),
                    "lineno": line,
                    "in_app": True,
                }
            )
    return result[-40:]


def _error(event: Mapping[str, Any]) -> dict[str, Any]:
    group = event.get("exception")
    values = group.get("values") if isinstance(group, dict) else None
    exceptions = []
    for exc in values if isinstance(values, list) else []:
        if isinstance(exc, dict):
            clean: dict[str, Any] = {"type": _code(exc.get("type"), "Exception")}
            frames = _frames(exc.get("stacktrace"))
            if frames:
                clean["stacktrace"] = {"frames": frames}
            exceptions.append(clean)
    level = event.get("level")
    result: dict[str, Any] = {"level": level if level in ("warning", "fatal", "error") else "error"}
    if exceptions:
        result["exception"] = {"values": exceptions[-8:]}
    else:
        result["message"] = "Application log event"
    return result


def _transaction(event: Mapping[str, Any]) -> dict[str, Any] | None:
    contexts = event.get("contexts")
    trace = contexts.get("trace") if isinstance(contexts, dict) else None
    if not isinstance(trace, dict):
        return None
    ids = {}
    for key, size in (("trace_id", 32), ("span_id", 16)):
        value = trace.get(key)
        if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{" + str(size) + "}", value):
            return None
        ids[key] = value
    op = trace.get("op")
    if op not in ("http.server", "queue.task.celery", "queue.process"):
        op = "other"
    return {
        "type": "transaction",
        "transaction": op,
        "contexts": {"trace": {**ids, "op": op}},
        "spans": [],
    }


def diagnostic_envelope(original: Envelope) -> Envelope | None:
    # SDK headers, attachments and profiles are added after before_send.
    # Start from an empty envelope so future SDK fields are opt-in.
    for item in original.items:
        event = item.get_event() or item.get_transaction_event()
        if not event:
            continue
        identifier = event.get("event_id")
        if not isinstance(identifier, str) or not re.fullmatch("[a-f0-9]{32}", identifier):
            return None
        result = Envelope(headers={"event_id": identifier})
        transaction = item.type == "transaction"
        clean = _transaction(event) if transaction else _error(event)
        if clean is None:
            return None
        clean.update(event_id=identifier, platform="python")
        for key in ("timestamp", "start_timestamp") if transaction else ("timestamp",):
            value = event.get(key)
            if not isinstance(value, str):
                return None
            try:
                clean[key] = datetime.fromisoformat(value).isoformat()
            except ValueError:
                return None
        release = event.get("release")
        if isinstance(release, str) and re.fullmatch(r"sha-[a-f0-9]{40}", release):
            clean["release"] = release
        if event.get("environment") in ("production", "staging"):
            clean["environment"] = event["environment"]
        result.add_item(Item(payload=PayloadRef(json=clean), type=item.type))
        return result
    return None


class DiagnosticTransport(HttpTransport):
    def capture_envelope(self, envelope: Envelope) -> None:
        clean = diagnostic_envelope(envelope)
        if clean is not None:
            super().capture_envelope(clean)
