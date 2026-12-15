from __future__ import annotations

import pytest
from django.core.cache import cache
from django.test import Client

from apps.content.models import ContentPage, ContentPageTranslation
from apps.content.services.pages import (
    get_cached_page,
    page_cache_key,
    save_page_translation,
)
from apps.i18n.models import Language


def _published_page(slug: str = "about-test") -> ContentPage:
    page = ContentPage.objects.create(slug=slug, is_published=True)
    language = Language.objects.get(code="en")
    ContentPageTranslation.objects.create(
        page=page,
        language=language,
        title="About the arcade",
        body="<p>Short browser games for a break.</p>",
        seo_title="About Breaktime Arcade",
        seo_description="What this portal is about.",
    )
    cache.delete(page_cache_key(slug))
    return page


@pytest.mark.django_db
def test_published_content_page_is_public_with_seo(anon_client: Client) -> None:
    page = _published_page()
    try:
        response = anon_client.get(f"/en/pages/{page.slug}/")

        assert response.status_code == 200
        content = response.content.decode()
        assert "About the arcade" in content
        assert "Short browser games for a break." in content
        assert 'rel="canonical"' in content
        assert f"/en/pages/{page.slug}/" in content
        assert 'hreflang="x-default"' in content
        assert 'data-testid="content-page"' in content
    finally:
        cache.delete(page_cache_key(page.slug))


@pytest.mark.django_db
def test_content_page_falls_back_to_english_translation(anon_client: Client) -> None:
    page = _published_page(slug="fallback-test")
    try:
        response = anon_client.get(f"/de/pages/{page.slug}/")

        assert response.status_code == 200
        assert "About the arcade" in response.content.decode()
    finally:
        cache.delete(page_cache_key(page.slug))


@pytest.mark.django_db
def test_unpublished_and_missing_content_pages_are_404(anon_client: Client) -> None:
    page = ContentPage.objects.create(slug="draft-test", is_published=False)
    ContentPageTranslation.objects.create(
        page=page,
        language=Language.objects.get(code="en"),
        title="Draft",
        body="<p>Not public</p>",
    )

    assert anon_client.get("/en/pages/draft-test/").status_code == 404
    assert anon_client.get("/en/pages/does-not-exist/").status_code == 404


@pytest.mark.django_db
def test_content_page_body_is_sanitized_before_publication() -> None:
    page = ContentPage.objects.create(slug="sanitize-test", is_published=False)
    result = save_page_translation(
        page,
        language=Language.objects.get(code="en"),
        title="Safe page",
        body='<p>hello</p><script>alert("x")</script>',
    )

    assert result.ok is True
    assert result.translation is not None
    assert "<script" not in result.translation.body
    assert get_cached_page(page.slug) is None


@pytest.mark.django_db
@pytest.mark.parametrize("title,body", [("Preview", "  "), ("  ", "<p>Incomplete</p>")])
def test_partial_page_uses_complete_translation_and_matches_sitemap(anon_client, title, body):
    from django.utils import timezone

    ru = Language.objects.get(code="ru")
    Language.objects.filter(pk=ru.pk).update(ui_ready_at=timezone.now())
    page = _published_page("partial-test")
    try:
        ContentPageTranslation.objects.create(page=page, language=ru, title=title, body=body)
        sitemap = anon_client.get("/ru/sitemap.xml")
        assert sitemap.status_code == 200
        assert b"/ru/pages/partial-test/" not in sitemap.content
        response = anon_client.get("/ru/pages/partial-test/")
        assert response.status_code == 200
        assert b"About the arcade" in response.content
        assert b'<article lang="en"' in response.content
        seo = response.context_data["seo"]
        assert seo.noindex and seo.canonical_url.endswith("/en/pages/partial-test/")
        assert {alt.hreflang for alt in seo.alternates} == {"en", "x-default"}
    finally:
        cache.delete(page_cache_key(page.slug))


@pytest.mark.django_db
def test_only_unready_page_translation_is_readable_without_search_alternates(anon_client):
    page = ContentPage.objects.create(slug="only-fr-test", is_published=True)
    Language.objects.filter(code="fr").update(ui_ready_at=None)
    ContentPageTranslation.objects.create(
        page=page,
        language=Language.objects.get(code="fr"),
        title="Bienvenue",
        body="<p>Bonjour</p>",
    )
    cache.delete(page_cache_key(page.slug))
    try:
        for language in ("en", "fr"):
            response = anon_client.get(f"/{language}/pages/only-fr-test/")
            assert response.status_code == 200 and b"Bienvenue" in response.content
            seo = response.context_data["seo"]
            assert seo.noindex and not seo.alternates
            assert b'<article lang="fr"' in response.content
    finally:
        cache.delete(page_cache_key(page.slug))


@pytest.mark.django_db
def test_page_fallback_prefers_ready_language_and_ignores_disabled_cached_text(anon_client):
    from django.utils import timezone

    from apps.i18n.services.language_registry import invalidate_language_cache

    page = ContentPage.objects.create(slug="ready-fallback", is_published=True)
    Language.objects.filter(code="de").update(ui_ready_at=None)
    Language.objects.filter(code="ru").update(ui_ready_at=timezone.now())
    for code in ("de", "ru"):
        ContentPageTranslation.objects.create(
            page=page, language=Language.objects.get(code=code), title=code, body=f"<p>{code}</p>"
        )
    cache.delete(page_cache_key(page.slug))
    try:
        assert get_cached_page(page.slug)
        response = anon_client.get("/en/pages/ready-fallback/")
        assert response.status_code == 200
        assert response.context_data["page_title"] == "ru"
        assert response.context_data["seo"].canonical_url.endswith("/ru/pages/ready-fallback/")
        Language.objects.filter(code__in=["de", "ru"]).update(is_active=False)
        invalidate_language_cache()
        assert anon_client.get("/en/pages/ready-fallback/").status_code == 404
    finally:
        invalidate_language_cache()
        cache.delete(page_cache_key(page.slug))


@pytest.mark.django_db
def test_ready_registry_failure_never_advertises_unconfirmed_locales(anon_client, monkeypatch):
    page = _published_page("registry-error")
    try:
        monkeypatch.setattr("apps.content.views.get_ready_language_codes_safely", lambda: [])
        response = anon_client.get("/en/pages/registry-error/")
        assert response.status_code == 200
        seo = response.context_data["seo"]
        assert seo.noindex and not seo.alternates
        monkeypatch.setattr("apps.content.views.get_active_language_codes_safely", lambda: [])
        unavailable = anon_client.get("/en/pages/registry-error/")
        assert unavailable.status_code == 503
        assert unavailable["Cache-Control"] == "no-store"
    finally:
        cache.delete(page_cache_key(page.slug))
