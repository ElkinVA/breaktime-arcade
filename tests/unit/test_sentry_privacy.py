"""Exercise the installed SDK and inspect the bytes immediately before HTTP."""

from datetime import UTC, datetime, timedelta

import pytest
from sentry_sdk import Client
from sentry_sdk.attachments import Attachment
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import HttpTransport

from config.sentry_privacy import DiagnosticTransport, diagnostic_envelope

MARKER = "synthetic-private-7d77"
RELEASE = "sha-" + "a" * 40


@pytest.fixture
def capture(monkeypatch):
    outgoing = []
    monkeypatch.setattr(
        HttpTransport, "capture_envelope", lambda _, envelope: outgoing.append(envelope)
    )
    client = Client(
        dsn="https://example@errors.invalid/1",
        transport=DiagnosticTransport,
        release=RELEASE,
        environment="production",
        default_integrations=False,
        auto_enabling_integrations=False,
    )
    try:
        yield client, outgoing
    finally:
        client.close()


def test_sdk_error_drops_request_locals_task_arguments_headers_and_attachments(capture):
    client, outgoing = capture
    frame = {
        "module": "apps.catalog.views",
        "function": "detail",
        "lineno": 35,
        "abs_path": f"/home/{MARKER}/views.py",
        "vars": {"request": MARKER},
        "context_line": MARKER,
    }
    event = {
        "message": MARKER,
        "user": {"id": MARKER, "ip_address": MARKER},
        "server_name": MARKER,
        "transaction": f"/account/{MARKER}/",
        "request": {"url": f"https://portal.invalid/{MARKER}", "headers": {"Cookie": MARKER}},
        "contexts": {"trace": {"dynamic_sampling_context": {"transaction": MARKER}}},
        "extra": {"celery-task": {"args": [MARKER], "kwargs": {"path": MARKER}}},
        "tags": {"owner": MARKER},
        "breadcrumbs": {"values": [{"message": MARKER}]},
        "exception": {
            "values": [{"type": "ValueError", "value": MARKER, "stacktrace": {"frames": [frame]}}]
        },
    }
    attachment = Attachment(bytes=MARKER.encode(), filename=MARKER)
    identifier = client.capture_event(event, hint={"attachments": [attachment]})
    (envelope,) = outgoing
    assert envelope.headers == {"event_id": identifier}
    (item,) = envelope.items
    assert item.type == "event"
    data = item.get_event()
    assert data["release"] == RELEASE
    assert data["environment"] == "production"
    assert data["exception"]["values"] == [
        {
            "type": "ValueError",
            "stacktrace": {
                "frames": [
                    {
                        "filename": "apps/catalog/views.py",
                        "function": "detail",
                        "lineno": 35,
                        "in_app": True,
                    }
                ]
            },
        }
    ]
    assert MARKER.encode() not in envelope.serialize()


def test_sampled_transaction_keeps_duration_without_route_or_queries(capture):
    client, outgoing = capture
    end = datetime.now(UTC)
    client.capture_event(
        {
            "type": "transaction",
            "transaction": MARKER,
            "start_timestamp": end - timedelta(seconds=2),
            "timestamp": end,
            "contexts": {
                "trace": {
                    "trace_id": "a" * 32,
                    "span_id": "b" * 16,
                    "op": "http.server",
                    "data": {"user": MARKER},
                }
            },
            "spans": [{"op": "db", "description": MARKER}],
        }
    )
    (envelope,) = outgoing
    (item,) = envelope.items
    data = item.get_transaction_event()
    assert data["transaction"] == "http.server"
    assert datetime.fromisoformat(data["timestamp"]) - datetime.fromisoformat(
        data["start_timestamp"]
    ) == timedelta(seconds=2)
    assert MARKER.encode() not in envelope.serialize()


def test_free_text_and_non_event_envelopes(capture):
    client, outgoing = capture
    client.capture_event({"message": MARKER, "level": "warning", "logentry": {"formatted": MARKER}})
    (envelope,) = outgoing
    assert MARKER.encode() not in envelope.serialize()
    assert envelope.items[0].get_event()["level"] == "warning"
    assert diagnostic_envelope(Envelope(headers={"data": MARKER})) is None
    invalid = Envelope()
    invalid.add_event({"event_id": MARKER})
    assert diagnostic_envelope(invalid) is None
