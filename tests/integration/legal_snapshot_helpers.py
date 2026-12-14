"""Test-only helpers for signed registration legal snapshots."""

from __future__ import annotations

import secrets
from typing import Any

from django.core import signing

from apps.content.services.legal import (
    REGISTRATION_SNAPSHOT_FORMAT_VERSION,
    REGISTRATION_SNAPSHOT_SALT,
)

_TERMS_DOCUMENT_ID = "00000000-0000-0000-0000-000000000001"
_TERMS_VERSION_ID = "00000000-0000-0000-0000-000000000002"
_PRIVACY_DOCUMENT_ID = "00000000-0000-0000-0000-000000000003"
_PRIVACY_VERSION_ID = "00000000-0000-0000-0000-000000000004"


def sign_snapshot_payload(payload: Any) -> str:
    """Sign an arbitrary payload with the production salt (tests only)."""
    return signing.dumps(payload, salt=REGISTRATION_SNAPSHOT_SALT, compress=True)


def issue_token() -> str:
    """Issue a real server snapshot for the currently published versions."""
    from apps.content.services.legal import issue_registration_snapshot

    return issue_registration_snapshot()


def synthetic_token(
    *,
    terms_label: str = "v1",
    privacy_label: str = "p1",
    terms_document_id: str = _TERMS_DOCUMENT_ID,
    terms_version_id: str = _TERMS_VERSION_ID,
    privacy_document_id: str = _PRIVACY_DOCUMENT_ID,
    privacy_version_id: str = _PRIVACY_VERSION_ID,
) -> str:
    """Build a correctly signed synthetic snapshot for doc-gate tests."""
    return sign_snapshot_payload(
        {
            "v": REGISTRATION_SNAPSHOT_FORMAT_VERSION,
            "nonce": secrets.token_urlsafe(16),
            "terms": {
                "code": "terms",
                "document_id": terms_document_id,
                "version_id": terms_version_id,
                "label": terms_label,
            },
            "privacy": {
                "code": "privacy",
                "document_id": privacy_document_id,
                "version_id": privacy_version_id,
                "label": privacy_label,
            },
        }
    )


def wrong_salt_token() -> str:
    return signing.dumps(
        {
            "v": REGISTRATION_SNAPSHOT_FORMAT_VERSION,
            "nonce": secrets.token_urlsafe(16),
        },
        salt="wrong-registration-snapshot-salt",
        compress=True,
    )


def tamper_token(token: str) -> str:
    """Change one character so the signature no longer verifies."""
    if not token:
        return "tampered"
    index = len(token) // 2
    replacement = "A" if token[index] != "A" else "B"
    return token[:index] + replacement + token[index + 1 :]
