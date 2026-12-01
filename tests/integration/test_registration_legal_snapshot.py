"""Signed registration legal snapshot acceptance tests (003)."""

from __future__ import annotations

import time
from typing import Any

import pytest
from django.core.cache import cache, caches
from django.test import Client, override_settings
from tests.integration.legal_helpers import draft_version, publish_version
from tests.integration.legal_snapshot_helpers import (
    sign_snapshot_payload,
    tamper_token,
    wrong_salt_token,
)

from apps.accounts.models import (
    EmailAddress,
    NicknameHistory,
    User,
    UserLegalAcceptance,
    UserProfile,
)
from apps.accounts.services.rate_limit import ALLOWED
from apps.content.services.legal import (
    REGISTRATION_SNAPSHOT_FORMAT_VERSION,
    publish_legal_version,
    verify_registration_snapshot,
)

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}

REGISTER_PATH = "/en/auth/register/"
PASSWORD = "correct horse battery staple"


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()
    caches["throttle"].clear()
    yield
    cache.clear()
    caches["throttle"].clear()


@pytest.fixture(autouse=True)
def _bypass_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("apps.accounts.views.registration_attempt", lambda device, ip: ALLOWED)
    monkeypatch.setattr("apps.accounts.views.release_registration", lambda device, ip: None)


def _payload(snapshot: str, **overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "login": "snapshot_user",
        "nickname": "SnapshotUser",
        "password1": PASSWORD,
        "password2": PASSWORD,
        "email": "snapshot@example.com",
        "age_confirmed": "on",
        "terms_accepted": "on",
        "privacy_accepted": "on",
        "legal_snapshot": snapshot,
    }
    data.update(overrides)
    return data


def _post(client: Client, snapshot: str, **overrides: object):
    return client.post(REGISTER_PATH, _payload(snapshot, **overrides))


def _token_from_get(client: Client | None = None) -> str:
    response = (client or Client()).get(REGISTER_PATH)
    assert response.status_code == 200
    assert response.context["legal_docs_available"] is True
    return str(response.context["form"].initial["legal_snapshot"])


def _assert_no_rows() -> None:
    assert User.objects.count() == 0
    assert UserProfile.objects.count() == 0
    assert NicknameHistory.objects.count() == 0
    assert EmailAddress.objects.count() == 0
    assert UserLegalAcceptance.objects.count() == 0


def _base_payload() -> dict[str, Any]:
    return {
        "v": REGISTRATION_SNAPSHOT_FORMAT_VERSION,
        "nonce": "tab-nonce",
        "terms": {
            "code": "terms",
            "document_id": "00000000-0000-0000-0000-000000000001",
            "version_id": "00000000-0000-0000-0000-000000000002",
            "label": "pin-v1",
        },
        "privacy": {
            "code": "privacy",
            "document_id": "00000000-0000-0000-0000-000000000003",
            "version_id": "00000000-0000-0000-0000-000000000004",
            "label": "pin-p1",
        },
    }


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_get_issues_valid_signed_snapshot() -> None:
    _terms_document, terms = publish_version("terms", "pin-v1")
    _privacy_document, privacy = publish_version("privacy", "pin-p1")

    response = Client().get(REGISTER_PATH)

    assert response.status_code == 200
    assert response.context["legal_docs_available"] is True
    snapshot = verify_registration_snapshot(str(response.context["form"].initial["legal_snapshot"]))
    assert snapshot.format_version == REGISTRATION_SNAPSHOT_FORMAT_VERSION
    assert snapshot.nonce
    assert snapshot.terms.code == "terms"
    assert snapshot.terms.document_id == str(terms.document_id)
    assert snapshot.terms.version_id == str(terms.pk)
    assert snapshot.terms.label == "pin-v1"
    assert snapshot.privacy.code == "privacy"
    assert snapshot.privacy.document_id == str(privacy.document_id)
    assert snapshot.privacy.version_id == str(privacy.pk)
    assert snapshot.privacy.label == "pin-p1"
    body = response.content.decode()
    assert 'name="legal_snapshot"' in body
    assert 'name="terms_version"' not in body
    assert 'name="privacy_version"' not in body


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_success_stores_exact_snapshot_labels() -> None:
    _terms_document, terms = publish_version("terms", "pin-v1")
    _privacy_document, privacy = publish_version("privacy", "pin-p1")
    token = _token_from_get()

    response = _post(Client(), token)

    assert response.status_code == 302
    acceptance = UserLegalAcceptance.objects.get(user__login="snapshot_user")
    assert acceptance.terms_version == terms.version == "pin-v1"
    assert acceptance.privacy_version == privacy.version == "pin-p1"


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_missing_snapshot_is_rejected() -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")

    response = _post(Client(), "")

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_random_forged_and_wrong_salt_snapshots_are_rejected() -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")

    for token in ("forged", "random-token", wrong_salt_token()):
        response = _post(Client(), token)
        assert response.status_code == 200
        assert response.context["form"].non_field_errors()
        _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_modified_snapshot_is_rejected() -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    token = _token_from_get()

    response = _post(Client(), tamper_token(token))

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_expired_snapshot_is_rejected(monkeypatch: pytest.MonkeyPatch, settings) -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    token = _token_from_get()
    future = time.time() + settings.REGISTRATION_LEGAL_SNAPSHOT_MAX_AGE_SECONDS + 5
    monkeypatch.setattr("django.core.signing.time.time", lambda: future)

    response = _post(Client(), token)

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_stale_snapshot_after_publication_is_rejected(settings) -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    old_snapshot = _token_from_get()
    _document, second_terms = draft_version("terms", "pin-v2")
    publish_legal_version(second_terms)
    settings.TERMS_VERSION = "pin-v2"

    response = _post(Client(), old_snapshot)

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_old_snapshot_rejects_forged_current_labels(settings) -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    old_snapshot = _token_from_get()
    _document, second_terms = draft_version("terms", "pin-v2")
    publish_legal_version(second_terms)
    settings.TERMS_VERSION = "pin-v2"

    response = _post(
        Client(),
        old_snapshot,
        terms_version="pin-v2",
        privacy_version="pin-p1",
    )

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_direct_current_labels_without_snapshot_are_rejected() -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")

    response = _post(
        Client(),
        "",
        terms_version="pin-v1",
        privacy_version="pin-p1",
    )

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_fresh_get_after_publication_issues_valid_snapshot(settings) -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    _token_from_get()
    _document, second_terms = draft_version("terms", "pin-v2")
    publish_legal_version(second_terms)
    settings.TERMS_VERSION = "pin-v2"

    refreshed = Client().get(REGISTER_PATH)
    snapshot = verify_registration_snapshot(
        str(refreshed.context["form"].initial["legal_snapshot"])
    )
    assert snapshot.terms.label == "pin-v2"
    assert snapshot.privacy.label == "pin-p1"

    response = _post(
        Client(),
        str(refreshed.context["form"].initial["legal_snapshot"]),
    )

    assert response.status_code == 302
    acceptance = UserLegalAcceptance.objects.get(user__login="snapshot_user")
    assert acceptance.terms_version == "pin-v2"
    assert acceptance.privacy_version == "pin-p1"


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_two_tabs_keep_independent_valid_snapshots() -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    first_client = Client()
    second_client = Client()
    first_token = _token_from_get(first_client)
    second_token = _token_from_get(second_client)
    assert first_token != second_token

    first = _post(
        first_client,
        first_token,
        login="tab_one",
        nickname="TabOne",
        email="tab-one@example.com",
    )
    second = _post(
        second_client,
        second_token,
        login="tab_two",
        nickname="TabTwo",
        email="tab-two@example.com",
    )

    assert first.status_code == 302
    assert second.status_code == 302
    assert UserLegalAcceptance.objects.get(user__login="tab_one").terms_version == "pin-v1"
    assert UserLegalAcceptance.objects.get(user__login="tab_two").terms_version == "pin-v1"


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
@pytest.mark.parametrize(
    "payload",
    [
        {**_base_payload(), "v": 2},
        {**_base_payload(), "v": True},
        {**_base_payload(), "extra": "field"},
        {
            **_base_payload(),
            "terms": {**_base_payload()["terms"], "code": "privacy"},
        },
        {
            **_base_payload(),
            "privacy": {**_base_payload()["privacy"], "label": 123},
        },
        {
            **_base_payload(),
            "terms": {
                **_base_payload()["terms"],
                "document_id": 123,
            },
        },
    ],
)
def test_signed_wrong_structure_is_rejected(payload: dict[str, Any]) -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    token = sign_snapshot_payload(payload)

    response = _post(Client(), token)

    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    _assert_no_rows()
