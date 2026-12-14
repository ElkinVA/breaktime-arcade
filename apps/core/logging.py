"""JSON-логи с request-id (§2.24)."""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

_request_id: ContextVar[str] = ContextVar("request_id", default="-")
_CAPABILITY_PATH_RE = re.compile(
    r"(/(?:candidate-runtime/[0-9a-fA-F-]{36}/|draft-runtime/"
    r"|auth/verify-email/|auth/password-reset/confirm/))[^/?#\s]+",
    re.IGNORECASE,
)
_CAPABILITY_QUERY_RE = re.compile(r"(?:[?&;]token=)[^&\s;]+", re.IGNORECASE)


def redact_capability(value: str) -> str:
    value = _CAPABILITY_PATH_RE.sub(r"\1REDACTED", value)
    return _CAPABILITY_QUERY_RE.sub("token=REDACTED", value)


class RedactCapabilityFilter(logging.Filter):
    """Strip short-lived runtime and account tokens from every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and (
            _CAPABILITY_PATH_RE.search(record.msg) or _CAPABILITY_QUERY_RE.search(record.msg)
        ):
            # Format first so a placeholder in the sensitive segment is not lost.
            record.msg = redact_capability(record.getMessage())
            record.args = ()
        if isinstance(record.args, tuple):
            record.args = tuple(self._value(item) for item in record.args)
        elif isinstance(record.args, list):
            record.args = [self._value(item) for item in record.args]
        elif isinstance(record.args, dict):
            record.args = {key: self._value(item) for key, item in record.args.items()}
        return True

    @classmethod
    def _value(cls, value: Any) -> Any:
        if isinstance(value, str):
            return redact_capability(value)
        return value


def set_request_id(value: str) -> None:
    _request_id.set(value)


def get_request_id() -> str:
    return _request_id.get()


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_capability(record.getMessage()),
            "request_id": get_request_id(),
        }
        if record.exc_info:
            payload["exception"] = redact_capability(self.formatException(record.exc_info))
        # Whitelisted fields are emitted verbatim. Callers must pass ``error``
        # as an exception class name (``type(exc).__name__``), never raw
        # exception text or ``str(exc)``: messages can carry secrets, client
        # identities or backend details into structured logs.
        for key in (
            "event",
            "actor",
            "game_id",
            "session_id",
            "duration_ms",
            "job_id",
            "task_id",
            "package_hash",
            "zip_bytes",
            "extracted_bytes",
            "file_count",
            "outcome",
            "error_code",
            "attempts",
            "queue",
            "limits",
            "task_name",
            "redelivered",
            "retries",
            "exception_type",
            "worker",
            "worker_pid",
            "exitcode",
            "room_id",
            "room_version",
            "room_status",
            "phase",
            "command",
            "outcome",
            "lock_wait_ms",
            "member_count",
            "expired_count",
            "cleaned_count",
            "forfeited_count",
            "replayed",
            "conflict",
            "rows",
            "query_count",
            "scope",
            "layer",
            "retry_after",
            "window",
            "suppressed",
            "error",
            "fail_closed",
        ):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        return json.dumps(payload, ensure_ascii=False)
