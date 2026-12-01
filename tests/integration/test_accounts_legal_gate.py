from __future__ import annotations

import pytest
from django.core.cache import cache, caches
from django.test import Client, override_settings
from tests.integration.legal_helpers import draft_version, publish_version

from apps.accounts.models import User, UserLegalAcceptance, UserProfile
from apps.accounts.services.rate_limit import ALLOWED
from apps.content.models import LegalDocumentVersion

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

    response = Client().post("/en/auth/register/", _payload())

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

    response = Client().post("/en/auth/register/", _payload(marketing_consent="on"))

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
