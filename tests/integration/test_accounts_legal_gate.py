from __future__ import annotations

import pytest
from django.core.cache import cache, caches
from django.test import Client, override_settings
from tests.integration.legal_helpers import draft_version, publish_version
from tests.integration.legal_snapshot_helpers import (
    synthetic_token,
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
from apps.content.models import LegalDocumentVersion
from apps.content.services.legal import (
    issue_registration_snapshot,
    publish_legal_version,
    verify_registration_snapshot,
)

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


def _payload(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "login": "legal_user",
        "nickname": "LegalUser",
        "password1": "correct horse battery staple",
        "password2": "correct horse battery staple",
        "email": "legal@example.com",
        "age_confirmed": "on",
        "terms_accepted": "on",
        "privacy_accepted": "on",
        "legal_snapshot": synthetic_token(),
    }
    data.update(overrides)
    return data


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


def _assert_blocked(response, *, reason: str = "") -> None:
    assert response.status_code == 200
    errors = response.context["form"].non_field_errors()
    assert errors
    assert "юридические документы не опубликованы" in str(errors[0])
    assert User.objects.count() == 0
    assert UserProfile.objects.count() == 0
    assert UserLegalAcceptance.objects.count() == 0
    if reason:
        assert reason in str(errors[0]) or reason == ""


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="v1", PRIVACY_VERSION="p1")
def test_missing_documents_block_registration() -> None:
    _assert_blocked(Client().post("/en/auth/register/", _payload()))


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="v1", PRIVACY_VERSION="p1")
def test_post_fail_closed_hides_form_and_keeps_links() -> None:
    response = Client().post("/en/auth/register/", _payload())

    assert response.status_code == 200
    assert response.context["legal_docs_available"] is False
    body = response.content.decode()
    assert 'data-testid="registration-unavailable"' in body
    assert 'href="/en/legal/terms/"' in body
    assert 'href="/en/legal/privacy/"' in body
    assert 'name="login"' not in body
    assert User.objects.count() == 0
    assert UserProfile.objects.count() == 0
    assert UserLegalAcceptance.objects.count() == 0


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="draft-v1", PRIVACY_VERSION="draft-p1")
def test_draft_document_blocks_registration() -> None:
    draft_version("terms", "draft-v1")
    draft_version("privacy", "draft-p1")
    _assert_blocked(Client().post("/en/auth/register/", _payload()))


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="v2", PRIVACY_VERSION="p1")
def test_version_mismatch_blocks_registration() -> None:
    publish_version("terms", "v1")
    publish_version("privacy", "p1")
    _assert_blocked(Client().post("/en/auth/register/", _payload()))


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="draft", PRIVACY_VERSION="p1")
def test_draft_setting_blocks_registration() -> None:
    publish_version("terms", "v1")
    publish_version("privacy", "p1")
    _assert_blocked(Client().post("/en/auth/register/", _payload()))


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="empty-v1", PRIVACY_VERSION="p1")
def test_empty_published_body_blocks_registration() -> None:
    publish_version("terms", "empty-v1", body="")
    publish_version("privacy", "p1")
    _assert_blocked(Client().post("/en/auth/register/", _payload()))


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="success-v1", PRIVACY_VERSION="success-p1")
def test_success_stores_exact_published_versions() -> None:
    terms = publish_version("terms", "success-v1")[1]
    privacy = publish_version("privacy", "success-p1")[1]

    response = Client().post(
        "/en/auth/register/",
        _payload(legal_snapshot=issue_registration_snapshot()),
    )

    assert response.status_code == 302
    user = User.objects.get(login="legal_user")
    acceptance = UserLegalAcceptance.objects.get(user=user)
    assert acceptance.terms_version == terms.version == "success-v1"
    assert acceptance.privacy_version == privacy.version == "success-p1"
    assert LegalDocumentVersion.objects.filter(
        document__code="terms",
        version=acceptance.terms_version,
        status=LegalDocumentVersion.STATUS_PUBLISHED,
    ).exists()
    assert user.profile.marketing_consent_at is None
    assert user.profile.age_confirmed_at is not None


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    TERMS_VERSION="marketing-v1",
    PRIVACY_VERSION="marketing-p1",
)
def test_marketing_consent_remains_optional_and_independent() -> None:
    publish_version("terms", "marketing-v1")
    publish_version("privacy", "marketing-p1")

    response = Client().post(
        "/en/auth/register/",
        _payload(
            marketing_consent="on",
            legal_snapshot=issue_registration_snapshot(),
        ),
    )

    assert response.status_code == 302
    user = User.objects.get(login="legal_user")
    assert user.profile.marketing_consent_at is not None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="age-v1", PRIVACY_VERSION="age-p1")
def test_age_check_still_runs_first() -> None:
    publish_version("terms", "age-v1")
    publish_version("privacy", "age-p1")

    response = Client().post("/en/auth/register/", _payload(age_confirmed=""))

    assert response.status_code == 200
    assert "age_confirmed" in response.context["form"].errors
    assert User.objects.count() == 0


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_get_exposes_exact_signed_snapshot() -> None:
    _terms_document, terms = publish_version("terms", "pin-v1")
    _privacy_document, privacy = publish_version("privacy", "pin-p1")

    response = Client().get("/en/auth/register/")

    assert response.status_code == 200
    assert response.context["legal_docs_available"] is True
    form = response.context["form"]
    snapshot = verify_registration_snapshot(form.initial["legal_snapshot"])
    assert snapshot.format_version == 1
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
def test_missing_or_forged_snapshot_blocks_registration() -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")
    valid = issue_registration_snapshot()

    for payload in (
        _payload(legal_snapshot=""),
        _payload(legal_snapshot="forged"),
        _payload(legal_snapshot=wrong_salt_token()),
        _payload(legal_snapshot=tamper_token(valid)),
    ):
        response = Client().post("/en/auth/register/", payload)
        assert response.status_code == 200
        assert response.context["form"].non_field_errors()
        assert User.objects.count() == 0
        assert UserProfile.objects.count() == 0
        assert NicknameHistory.objects.count() == 0
        assert EmailAddress.objects.count() == 0
        assert UserLegalAcceptance.objects.count() == 0


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES, TERMS_VERSION="pin-v1", PRIVACY_VERSION="pin-p1")
def test_stale_form_is_rejected_and_refresh_succeeds(settings) -> None:
    publish_version("terms", "pin-v1")
    publish_version("privacy", "pin-p1")

    first = Client().get("/en/auth/register/")
    old_snapshot = first.context["form"].initial["legal_snapshot"]

    _document, second_terms = draft_version("terms", "pin-v2")
    publish_legal_version(second_terms)
    settings.TERMS_VERSION = "pin-v2"

    stale = Client().post(
        "/en/auth/register/",
        _payload(
            legal_snapshot=old_snapshot,
            terms_version="pin-v2",
            privacy_version="pin-p1",
        ),
    )

    assert stale.status_code == 200
    errors = stale.context["form"].non_field_errors()
    assert errors
    assert "устарела" in str(errors[0])
    assert User.objects.count() == 0
    assert UserProfile.objects.count() == 0
    assert NicknameHistory.objects.count() == 0
    assert EmailAddress.objects.count() == 0
    assert UserLegalAcceptance.objects.count() == 0

    refreshed = Client().get("/en/auth/register/")
    refreshed_snapshot = verify_registration_snapshot(
        refreshed.context["form"].initial["legal_snapshot"]
    )
    assert refreshed_snapshot.terms.label == "pin-v2"
    assert refreshed_snapshot.privacy.label == "pin-p1"

    accepted = Client().post(
        "/en/auth/register/",
        _payload(legal_snapshot=refreshed.context["form"].initial["legal_snapshot"]),
    )
    assert accepted.status_code == 302
    acceptance = UserLegalAcceptance.objects.get(user__login="legal_user")
    assert acceptance.terms_version == "pin-v2"
    assert acceptance.privacy_version == "pin-p1"


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_get_without_published_documents_hides_form_and_keeps_links() -> None:
    response = Client().get("/en/auth/register/")

    assert response.status_code == 200
    assert response.context["legal_docs_available"] is False
    body = response.content.decode()
    assert 'data-testid="registration-unavailable"' in body
    assert 'href="/en/legal/terms/"' in body
    assert 'href="/en/legal/privacy/"' in body
    assert 'name="login"' not in body


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_registration_links_point_to_published_legal_routes() -> None:
    response = Client().get("/en/auth/register/")

    assert response.status_code == 200
    body = response.content.decode()
    assert 'href="/en/legal/terms/"' in body
    assert 'href="/en/legal/privacy/"' in body

    russian = Client().get("/ru/auth/register/")
    russian_body = russian.content.decode()
    assert 'href="/ru/legal/terms/"' in russian_body
    assert 'href="/ru/legal/privacy/"' in russian_body
