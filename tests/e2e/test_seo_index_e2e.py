"""Real-browser SEO index/noindex and private-page header checks (OD-SEO-001)."""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")

pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip(
        "BA_E2E не включён; задайте BA_E2E=1 и BA_E2E_BASE_URL",
        allow_module_level=True,
    )


@pytest.fixture(scope="module")
def browser() -> Browser:
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(headless=True)
        yield instance
        instance.close()


@pytest.fixture
def page(browser: Browser) -> Page:
    context = browser.new_context(
        ignore_https_errors=True,
        viewport={"width": 1280, "height": 900},
    )
    instance = context.new_page()
    yield instance
    context.close()


def test_clean_catalog_is_indexable_and_filtered_catalog_is_noindex(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    assert page.locator('meta[name="robots"]').count() == 0

    filtered = page.goto(
        f"{BASE_URL}/en/games/?genre=casual&sort=old",
        wait_until="domcontentloaded",
    )
    assert filtered is not None
    assert filtered.status == 200
    assert page.locator('meta[name="robots"]').get_attribute("content") == "noindex,follow"
    assert page.locator('link[rel="alternate"]').count() == 0


def test_private_pages_and_play_shell_expose_noindex_headers(page: Page) -> None:
    login = page.request.get(f"{BASE_URL}/en/auth/login/")
    assert login.status == 200
    assert "noindex" in login.headers.get("x-robots-tag", "")

    play = page.request.get(f"{BASE_URL}/en/games/whos-undercover/play/")
    assert play.status == 200
    assert "noindex" in play.headers.get("x-robots-tag", "")


def test_sitemap_index_lists_only_ready_locales_and_robots_does_not_block_noindex(
    page: Page,
) -> None:
    sitemap = page.request.get(f"{BASE_URL}/sitemap.xml")
    assert sitemap.status == 200
    body = sitemap.text()
    assert "/en/sitemap.xml" in body
    assert "/de/sitemap.xml" not in body

    robots = page.request.get(f"{BASE_URL}/robots.txt")
    assert robots.status == 200
    text = robots.text()
    assert "Disallow: /account/" not in text
    assert "Disallow: /*/games/*/play/" not in text


def test_english_sitemap_matches_server_rendered_pages(browser: Browser) -> None:
    """Crawl the seeded portal without running its scripts or relying on client rendering."""
    catalog = f"{BASE_URL}/en/games/"
    cards = {
        catalog + slug + "/" for slug in ("neon-snake", "whos-undercover", "whos-undercover-live")
    }
    with browser.new_context(ignore_https_errors=True, java_script_enabled=False) as context:
        page = context.new_page()
        sitemap = page.request.get(f"{BASE_URL}/en/sitemap.xml", max_redirects=0)
        assert sitemap.status == 200
        xml = sitemap.body().decode("utf-8")
        assert "<!DOCTYPE" not in xml
        root = ET.fromstring(xml)  # noqa: S314 - local seeded portal, no DTD
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        assert root.tag == f"{ns}urlset"
        urls = [node.findtext(f"{ns}loc") or "" for node in root.findall(f"{ns}url")]
        assert len(urls) == len(set(urls))
        assert {f"{BASE_URL}/en/", catalog, *cards} <= set(urls)

        for url in urls:
            assert url.startswith(f"{BASE_URL}/en/") and "?" not in url and "#" not in url
            response = page.goto(url, wait_until="domcontentloaded")
            assert response is not None and response.status == 200, url
            assert response.request.redirected_from is None and page.url == url
            assert "noindex" not in response.headers.get("x-robots-tag", "").lower(), url
            assert not page.locator('meta[name="robots"][content*="noindex" i]').count(), url
            assert page.locator('link[rel="canonical"]').get_attribute("href") == url
            assert page.locator('meta[property="og:url"]').get_attribute("content") == url
            assert page.locator("h1").is_visible(), url

            if url.startswith(catalog) and url != catalog:
                alternate = page.locator('link[rel="alternate"][hreflang="en"]')
                assert alternate.get_attribute("href") == url
                blocks = page.locator('script[type="application/ld+json"]').all_text_contents()
                data = [json.loads(block) for block in blocks]
                (game,) = [item for item in data if "VideoGame" in item["@type"]]
                assert game["url"] == url
                assert game["name"] == page.locator("h1").inner_text().strip()
                assert page.get_by_text(game["description"], exact=True).is_visible(), url
