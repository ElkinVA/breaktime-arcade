from __future__ import annotations

from datetime import date

import pytest
from django.test import Client
from tests.integration.legal_helpers import draft_version, publish_version

from apps.content.models import LegalDocument
from apps.i18n.models import Language
from apps.i18n.services.language_registry import invalidate_language_cache


@pytest.mark.django_db
def test_published_terms_and_privacy_render_in_en_and_ru() -> None:
    publish_version(
        "terms",
        "public-v1",
        body="<p>Terms body for the public page.</p>",
        effective_date=date(2026, 12, 1),
    )
    publish_version("privacy", "privacy-v1", body="<p>Privacy body.</p>")
    client = Client()

    english = client.get("/en/legal/terms/")
    russian = client.get("/ru/legal/terms/")
    privacy = client.get("/en/legal/privacy/")

    assert english.status_code == 200
    assert russian.status_code == 200
    assert privacy.status_code == 200
    english_body = english.content.decode()
    assert "Terms body for the public page." in english_body
    assert "Version public-v1" in english_body
    assert "Effective 2026-12-01" in english_body
    assert 'rel="canonical"' in english_body
    assert "/en/legal/terms/" in english_body
    assert 'hreflang="ru"' in english_body
    assert 'hreflang="x-default"' in english_body
    assert 'data-testid="legal-page"' in english_body
    assert "Privacy body." in privacy.content.decode()


@pytest.mark.django_db
def test_unpublished_and_draft_content_is_not_served() -> None:
    document, draft = draft_version("terms", "draft-secret", body="<p>DRAFT SECRET</p>")
    assert document.code == "terms"
    assert draft.status == "draft"

    response = Client().get("/en/legal/terms/")

    assert response.status_code == 200
    body = response.content.decode()
    assert "not been published" in body
    assert "DRAFT SECRET" not in body
    assert 'data-testid="legal-unpublished"' in body
    assert "noindex" in response["X-Robots-Tag"]
    assert 'rel="canonical"' not in body


@pytest.mark.django_db
def test_legacy_legal_urls_redirect_by_accept_language() -> None:
    publish_version("terms", "legacy-v1")
    publish_version("privacy", "legacy-privacy-v1")
    client = Client()

    russian = client.get("/legal/terms/", HTTP_ACCEPT_LANGUAGE="ru")
    english = client.get("/legal/privacy/", HTTP_ACCEPT_LANGUAGE="en")
    # LocaleMiddleware turns an unprefixed 404 into a language-prefixed URL;
    # following it proves the slug still ends as a real 404.
    unknown = client.get("/legal/unknown/", HTTP_ACCEPT_LANGUAGE="en", follow=True)

    assert russian.status_code == 302
    assert russian.url == "/ru/legal/terms/"
    assert "Accept-Language" in russian["Vary"]
    assert english.status_code == 302
    assert english.url == "/en/legal/privacy/"
    assert unknown.status_code == 404


@pytest.mark.django_db
def test_fallback_badge_when_a_new_language_is_activated_after_publish() -> None:
    publish_version("terms", "fallback-v1", body="<p>English fallback body.</p>")
    Language.objects.create(code="it", name="Italiano", sort_order=90, is_active=True)
    invalidate_language_cache()
    try:
        response = Client().get("/it/legal/terms/")

        assert response.status_code == 200
        body = response.content.decode()
        assert "English fallback body." in body
        assert 'data-testid="legal-fallback"' in body
        assert "/it/legal/terms/" in body

        sitemap = Client().get("/it/sitemap.xml").content.decode()
        assert "/it/legal/terms/" not in sitemap
    finally:
        # The language registry is process/Redis-cached; a transaction rollback
        # does not remove the temporary language from that cache.
        Language.objects.filter(code="it").delete()
        invalidate_language_cache()


@pytest.mark.django_db
def test_legal_body_is_sanitized_before_publication() -> None:
    publish_version(
        "privacy",
        "xss-v1",
        body='<p>safe</p><script>alert("x")</script><img src=x onerror=alert(1)>',
    )

    response = Client().get("/en/legal/privacy/")

    assert response.status_code == 200
    body = response.content.decode()
    assert "safe" in body
    assert '<script>alert("x")</script>' not in body
    assert "onerror" not in body
    assert "<img src=x" not in body


@pytest.mark.django_db
def test_unknown_legal_slug_is_404() -> None:
    assert Client().get("/en/legal/unknown/").status_code == 404


@pytest.mark.django_db
def test_sitemap_contains_only_published_legal_documents() -> None:
    publish_version("terms", "sitemap-v1")
    # privacy is seeded but deliberately remains unpublished
    LegalDocument.objects.get_or_create(code="privacy", defaults={"is_active": True})

    body = Client().get("/en/sitemap.xml").content.decode()

    assert "/en/legal/terms/" in body
    assert "/en/legal/privacy/" not in body
