"""Real-browser SEO index/noindex and private-page header checks (OD-SEO-001)."""

from __future__ import annotations

import os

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
