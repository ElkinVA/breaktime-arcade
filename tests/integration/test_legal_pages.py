"""Public legal pages, locale fallbacks and acceptance-version integrity."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from uuid import uuid4

import pytest
from django.conf import settings
from django.test import Client, override_settings
from django.utils import timezone

from apps.accounts.models import User, UserLegalAcceptance
from apps.core.legal import (
    LEGAL_DOCUMENTS,
    is_document_draft,
    legal_path,
    legal_version,
    ready_language_codes,
    registration_snapshot,
)
from apps.i18n.services.language_registry import invalidate_language_cache

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


@pytest.fixture(autouse=True)
def _fresh_language_cache() -> Iterator[None]:
    invalidate_language_cache()
    yield
    invalidate_language_cache()


def _origin() -> str:
    return settings.PORTAL_ORIGIN.rstrip("/")


def _identity() -> tuple[str, str]:
    suffix = uuid4().hex[:10]
    return f"legal{suffix}", f"Legal{suffix}"


def _registration_payload() -> dict[str, object]:
    login, nickname = _identity()
    return {
        "login": login,
        "nickname": nickname,
        "password1": "correct horse battery staple",
        "password2": "correct horse battery staple",
        "age_confirmed": "on",
        "terms_accepted": "on",
        "legal_snapshot": registration_snapshot(),
        "privacy_accepted": "on",
    }


def _content(response) -> str:  # noqa: ANN001 - Django test response
    return response.content.decode("utf-8")


@pytest.mark.django_db
def test_guest_reads_english_draft_terms() -> None:
    response = Client().get("/en/legal/terms/")
    body = _content(response)

    assert response.status_code == 200
    assert 'data-testid="legal-draft-banner"' in body
    assert "Draft — pending owner/legal approval" in body
    assert "Terms &amp; Game Rules" in body
    assert 'data-testid="legal-version">draft<' in body
    assert "Draft — not legally approved" in body
    assert '<meta name="robots" content="noindex,follow">' in body
    assert f'<link rel="canonical" href="{_origin()}/en/legal/terms/">' in body
    assert 'hreflang="en"' in body
    assert 'hreflang="x-default"' in body
    for code in ("de", "nl", "ru", "fr", "es"):
        assert f'hreflang="{code}"' not in body


@pytest.mark.django_db
def test_guest_reads_english_draft_privacy_with_cookie_inventory() -> None:
    response = Client().get("/en/legal/privacy/")
    body = _content(response)

    assert response.status_code == 200
    assert 'data-testid="legal-draft-banner"' in body
    assert "Privacy Notice" in body
    assert "Cookies and similar technologies" in body
    for cookie_name in ("sessionid", "csrftoken", "django_language", "ba_theme", "ba_anon"):
        assert cookie_name in body
    for category in (
        "login",
        "nickname",
        "email",
        "password",
        "rating",
        "moderation",
        "IP address",
        "Legal acceptance",
        "backup",
        "provider",
    ):
        assert category.lower() in body.lower()
    assert "[OWNER/LEGAL ENTITY — TO BE PROVIDED]" in body
    assert "[PRIVACY CONTACT — TO BE PROVIDED]" in body
    assert "[PROCESSORS AND SAFEGUARDS — TO BE PROVIDED BY OWNER/LEGAL]" in body
    assert "mailto:" not in body
    assert "@example." not in body
    assert "Cookie Policy" not in body


@pytest.mark.django_db
def test_incomplete_locales_redirect_to_english_instead_of_404() -> None:
    client = Client()

    cases = {
        "/ru/legal/terms/": "/en/legal/terms/",
        "/de/legal/terms/": "/en/legal/terms/",
        "/ru/legal/privacy/": "/en/legal/privacy/",
    }
    for path, expected in cases.items():
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers["Location"] == expected


@pytest.mark.django_db
def test_legacy_unprefixed_legal_urls_redirect_safely() -> None:
    client = Client()

    terms = client.get("/legal/terms/")
    assert terms.status_code == 302
    assert terms.headers["Location"] == "/en/legal/terms/"
    assert "Accept-Language" in terms.headers["Vary"]

    privacy = client.get("/legal/privacy/", HTTP_ACCEPT_LANGUAGE="de")
    assert privacy.status_code == 302
    assert privacy.headers["Location"] == "/en/legal/privacy/"

    client.cookies["django_language"] = "en"
    cookie_terms = client.get("/legal/terms/", headers={"Accept-Language": "de"})
    assert cookie_terms.headers["Location"] == "/en/legal/terms/"


@pytest.mark.django_db
def test_unknown_legal_slug_is_404() -> None:
    assert Client().get("/en/legal/cookies/").status_code == 404


@pytest.mark.django_db
def test_footer_links_are_locale_aware_and_ready_only() -> None:
    english = _content(Client().get("/en/"))
    assert 'href="/en/legal/terms/"' in english
    assert 'href="/en/legal/privacy/"' in english

    russian = _content(Client().get("/ru/"))
    assert 'href="/en/legal/terms/"' in russian
    assert 'href="/en/legal/privacy/"' in russian
    assert 'href="/ru/legal/terms/"' not in russian
    assert 'href="/ru/legal/privacy/"' not in russian


@pytest.mark.django_db
def test_registration_links_and_versions_match_displayed_documents() -> None:
    response = Client().get("/en/auth/register/")
    body = _content(response)

    assert response.status_code == 200
    assert 'href="/en/legal/terms/"' in body
    assert 'href="/en/legal/privacy/"' in body
    assert 'data-testid="terms-version">draft<' in body
    assert 'data-testid="privacy-version">draft<' in body
    assert 'data-testid="registration-legal-draft"' in body

    russian = _content(Client().get("/ru/auth/register/"))
    assert 'href="/en/legal/terms/"' in russian
    assert 'href="/en/legal/privacy/"' in russian
    assert 'href="/ru/legal/terms/"' not in russian


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
@pytest.mark.parametrize("missing", ["terms_accepted", "privacy_accepted"])
def test_registration_is_blocked_without_mandatory_legal_checkbox(missing: str) -> None:
    payload = _registration_payload()
    payload.pop(missing)

    response = Client().post("/en/auth/register/", payload)

    assert response.status_code == 200
    assert missing in response.context["form"].errors
    assert not User.objects.filter(login=str(payload["login"])).exists()
    assert UserLegalAcceptance.objects.count() == 0


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    TERMS_VERSION="terms-2026-12-04",
    PRIVACY_VERSION="privacy-2026-12-04",
)
def test_registration_stores_exact_displayed_versions_and_timestamp() -> None:
    client = Client()
    payload = _registration_payload()

    page = client.get("/en/auth/register/")
    assert "terms-2026-12-04" in _content(page)
    assert "privacy-2026-12-04" in _content(page)

    response = client.post("/en/auth/register/", payload)
    assert response.status_code == 302

    acceptance = UserLegalAcceptance.objects.get(user__login=str(payload["login"]))
    assert acceptance.terms_version == "terms-2026-12-04"
    assert acceptance.privacy_version == "privacy-2026-12-04"
    assert acceptance.accepted_at is not None
    assert timezone.now() - acceptance.accepted_at < timedelta(minutes=1)

    profile = User.objects.get(login=str(payload["login"])).profile
    assert profile.marketing_consent_at is None


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    TERMS_VERSION=" terms-v1 ",
    PRIVACY_VERSION=" privacy-v1 ",
)
def test_registration_normalizes_displayed_and_stored_versions() -> None:
    client = Client()
    payload = _registration_payload()

    page = client.get("/en/auth/register/")
    assert 'data-testid="terms-version">terms-v1<' in _content(page)
    assert 'data-testid="privacy-version">privacy-v1<' in _content(page)

    assert client.post("/en/auth/register/", payload).status_code == 302
    acceptance = UserLegalAcceptance.objects.get(user__login=str(payload["login"]))
    assert acceptance.terms_version == "terms-v1"
    assert acceptance.privacy_version == "privacy-v1"


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_marketing_consent_is_separate_from_legal_acceptance() -> None:
    client = Client()
    payload = _registration_payload()
    payload["marketing_consent"] = "on"

    assert client.post("/en/auth/register/", payload).status_code == 302

    user = User.objects.get(login=str(payload["login"]))
    assert user.profile.marketing_consent_at is not None
    acceptance = user.legal_acceptances.get()
    assert acceptance.terms_version == legal_version(LEGAL_DOCUMENTS["terms"])
    assert acceptance.privacy_version == legal_version(LEGAL_DOCUMENTS["privacy"])


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_historical_acceptance_is_unchanged_and_new_version_applies_to_new_users() -> None:
    old = User.objects.create_user(login="old-legal-user", password="old password value")
    historical = UserLegalAcceptance.objects.create(
        user=old,
        terms_version="old-terms",
        privacy_version="old-privacy",
    )

    with override_settings(
        TERMS_VERSION="new-terms-2026-12-04",
        PRIVACY_VERSION="new-privacy-2026-12-04",
    ):
        payload = _registration_payload()
        assert Client().post("/en/auth/register/", payload).status_code == 302

    historical.refresh_from_db()
    assert historical.terms_version == "old-terms"
    assert historical.privacy_version == "old-privacy"

    new_acceptance = UserLegalAcceptance.objects.get(user__login=str(payload["login"]))
    assert new_acceptance.terms_version == "new-terms-2026-12-04"
    assert new_acceptance.privacy_version == "new-privacy-2026-12-04"


@pytest.mark.django_db
def test_approved_versions_remove_draft_banner_and_noindex() -> None:
    with override_settings(TERMS_VERSION="v1", PRIVACY_VERSION="p1"):
        response = Client().get("/en/legal/terms/")
        body = _content(response)
        assert response.status_code == 200
        assert 'data-testid="legal-draft-banner"' not in body
        assert '<meta name="robots" content="noindex,follow">' not in body
        assert 'data-testid="legal-version">v1<' in body
        assert "Published version" in body


@pytest.mark.django_db
def test_enforced_production_refuses_draft_page() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="draft",
        PRIVACY_VERSION="draft",
    ):
        response = Client().get("/en/legal/terms/")

    assert response.status_code == 503
    assert b"not approved for production" in response.content


@pytest.mark.django_db
def test_sitemap_excludes_draft_legal_pages() -> None:
    body = _content(Client().get("/en/sitemap.xml"))
    assert "/en/legal/terms/" not in body
    assert "/en/legal/privacy/" not in body


@pytest.mark.django_db
def test_sitemap_lists_only_approved_ready_legal_pages() -> None:
    with override_settings(TERMS_VERSION="v1", PRIVACY_VERSION="p1"):
        english = _content(Client().get("/en/sitemap.xml"))
        german = _content(Client().get("/de/sitemap.xml"))

    assert "/en/legal/terms/" in english
    assert "/en/legal/privacy/" in english
    assert "/de/legal/terms/" not in german
    assert "/de/legal/privacy/" not in german


@pytest.mark.django_db
def test_legal_path_uses_ready_locale_and_falls_back_to_english() -> None:
    assert legal_path("terms", "en") == "/en/legal/terms/"
    assert legal_path("privacy", "de") == "/en/legal/privacy/"
    assert ready_language_codes() == ("en",)
    assert is_document_draft(LEGAL_DOCUMENTS["terms"]) is True


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
@pytest.mark.parametrize("change", ["TERMS_VERSION", "PRIVACY_VERSION", "missing", "invalid"])
def test_registration_requires_fresh_consent(change: str) -> None:
    client = Client()
    url = "/en/auth/register/"
    payload = _registration_payload()
    payload["legal_snapshot"] = client.get(url).context["legal_snapshot"]
    overrides = {}
    if change == "missing":
        del payload["legal_snapshot"]
    elif change == "invalid":
        payload["legal_snapshot"] = "invalid"
    else:
        overrides[change] = "changed-v2"
    with override_settings(**overrides):
        response = client.post(url, payload)
        assert response.status_code == 200
        assert not User.objects.filter(login=payload["login"]).exists()
        for field in ("terms_accepted", "privacy_accepted"):
            assert not response.context["form"][field].value()
        payload["legal_snapshot"] = response.context["legal_snapshot"]
        assert client.post(url, payload).status_code == 302
