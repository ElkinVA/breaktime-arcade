"""Capability redaction in application logs."""

from __future__ import annotations

import logging

from apps.core.logging import JsonFormatter, RedactCapabilityFilter, redact_capability

TOKEN = "signed-secret-token"


def test_redact_capability_path_and_query() -> None:
    candidate = (
        "Not Found: /candidate-runtime/01a23b63-bb9c-7769-8ff2-35601eba7499/"
        f"{TOKEN}/index.html?token={TOKEN}"
    )
    redacted = redact_capability(candidate)
    assert TOKEN not in redacted
    assert "REDACTED" in redacted

    draft = f"Draft: /draft-runtime/{TOKEN}/index.html"
    assert TOKEN not in redact_capability(draft)

    uppercase = (
        f"Not Found: /candidate-runtime/01A23B63-BB9C-7769-8FF2-35601EBA7499/{TOKEN}/index.html"
    )
    assert TOKEN not in redact_capability(uppercase)
    assert TOKEN not in redact_capability(
        f"/Candidate-Runtime/01A23B63-BB9C-7769-8FF2-35601EBA7499/{TOKEN}/x"
    )

    assert TOKEN not in redact_capability(f"/draft-runtime/{TOKEN}/x?q=1;token={TOKEN}")


def test_log_filter_redacts_message_and_arguments() -> None:
    record = logging.LogRecord(
        name="django.request",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Not Found: %s",
        args=(f"/draft-runtime/{TOKEN}/index.html",),
        exc_info=None,
    )
    assert RedactCapabilityFilter().filter(record) is True
    assert TOKEN not in record.getMessage()

    list_record = logging.LogRecord(
        name="django.request",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Not Found: %s",
        args=[f"/draft-runtime/{TOKEN}/index.html"],
        exc_info=None,
    )
    assert RedactCapabilityFilter().filter(list_record) is True
    assert TOKEN not in list_record.getMessage()


def test_account_links_redacted_in_formatted_messages_and_exceptions() -> None:
    error = ValueError(f"/en/auth/verify-email/{TOKEN}/")
    record = logging.LogRecord(
        name="django.request",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Failed: /ru/auth/password-reset/confirm/%s/",
        args=(TOKEN,),
        exc_info=(type(error), error, None),
    )
    assert RedactCapabilityFilter().filter(record)
    assert TOKEN not in record.getMessage()
    rendered = JsonFormatter().format(record)
    assert TOKEN not in rendered
    assert "auth/password-reset/confirm/REDACTED/" in rendered
    assert "auth/verify-email/REDACTED/" in rendered
