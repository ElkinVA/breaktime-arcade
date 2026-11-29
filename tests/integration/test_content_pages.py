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
