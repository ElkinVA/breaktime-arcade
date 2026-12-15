"""Browser E2E for public legal pages, registration consent and cookies.

Requires a seeded published game (`make undercover-seed`; CI's e2e job does
this before `make e2e`) for the actual `django_language` cookie assertion.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Browser, Page, sync_playwright
from tests.e2e.fixture_utils import FixtureError, compose_exec

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
PASSWORD = "correct horse battery staple"
ALLOWED_COOKIES = {"sessionid", "csrftoken", "django_language", "ba_theme", "ba_anon"}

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


def _identity() -> tuple[str, str]:
    suffix = uuid.uuid4().hex[:10]
    return f"legal{suffix}", f"Legal{suffix}"


def _fill_registration(page: Page, login: str, nickname: str) -> None:
    page.goto(f"{BASE_URL}/en/auth/register/", wait_until="domcontentloaded")
    page.locator("[name=login]").fill(login)
    page.locator("[name=nickname]").fill(nickname)
    page.locator("[name=password1]").fill(PASSWORD)
    page.locator("[name=password2]").fill(PASSWORD)
    page.locator("[name=age_confirmed]").check()


def _acceptance_from_db(login: str) -> dict[str, str]:
    code = (
        "import json\n"
        "from apps.accounts.models import UserLegalAcceptance\n"
        f"row = UserLegalAcceptance.objects.get(user__login={login!r})\n"
        "print(json.dumps({\n"
        "    'terms': row.terms_version,\n"
        "    'privacy': row.privacy_version,\n"
        "    'accepted_at': row.accepted_at.isoformat(),\n"
        "}))\n"
    )
    try:
        result = compose_exec(["python", "manage.py", "shell", "-c", code])
    except FixtureError as exc:
        pytest.fail(str(exc), pytrace=False)
    for line in reversed(str(result.stdout).splitlines()):
        stripped = line.strip()
        if stripped.startswith("{"):
            return json.loads(stripped)
    pytest.fail(f"no acceptance JSON in shell output: {result.stdout!r}", pytrace=False)


def test_guest_reads_english_terms_and_privacy_drafts(page: Page) -> None:
    requests: list[str] = []
    page.on("request", lambda request: requests.append(request.url))

    terms = page.goto(f"{BASE_URL}/en/legal/terms/", wait_until="domcontentloaded")
    assert terms is not None and terms.status == 200
    assert page.locator('[data-testid="legal-draft-banner"]').is_visible()
    assert page.locator('[data-testid="legal-version"]').inner_text().strip() == "draft"
    assert page.locator("html").get_attribute("lang") == "en"
    assert page.locator("h1").inner_text().strip() == "Terms & Game Rules"

    privacy = page.goto(f"{BASE_URL}/en/legal/privacy/", wait_until="domcontentloaded")
    assert privacy is not None and privacy.status == 200
    body = page.locator('[data-testid="legal-body"]').inner_text()
    for cookie_name in ALLOWED_COOKIES:
        assert cookie_name in body
    assert "Draft — pending owner/legal approval" in page.content()

    cookie_names = {cookie["name"] for cookie in page.context.cookies()}
    assert cookie_names <= ALLOWED_COOKIES, cookie_names
    # The legal pages themselves must not set the language cookie; the actual
    # setter is exercised by test_cookie_inventory_matches_browser.
    assert "django_language" not in cookie_names

    expected_netloc = urlsplit(BASE_URL).netloc
    external = {
        urlsplit(url).netloc
        for url in requests
        if urlsplit(url).netloc and urlsplit(url).netloc != expected_netloc
    }
    assert external == set(), external


def test_cookie_inventory_matches_browser(page: Page) -> None:
    """Verify the actual Set-Cookie/browser behavior, not only page text.

    `django_language` is set by the game play view (the unprefixed session API
    needs the same language as the /<lang>/ page). The legal pages and the URL
    language switcher do not set it.
    """
    page.goto(f"{BASE_URL}/en/legal/privacy/", wait_until="domcontentloaded")
    legal_cookies = {cookie["name"] for cookie in page.context.cookies()}
    assert "django_language" not in legal_cookies
    assert legal_cookies <= ALLOWED_COOKIES

    play = page.goto(
        f"{BASE_URL}/en/games/whos-undercover/play/",
        wait_until="domcontentloaded",
    )
    assert play is not None and play.status == 200

    cookies = {cookie["name"]: cookie for cookie in page.context.cookies()}
    language = cookies.get("django_language")
    assert language is not None, cookies
    assert language["value"] == "en"
    assert language["expires"] == -1  # session cookie, no Max-Age
    assert language["path"] == "/"
    assert language["sameSite"] == "Lax"
    assert language["secure"] is True
    assert "csrftoken" in cookies
    assert cookies["csrftoken"]["expires"] > 0
    assert set(cookies) <= ALLOWED_COOKIES, cookies


def test_theme_toggle_sets_only_the_theme_cookie(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/", wait_until="domcontentloaded")
    page.locator("[data-theme-toggle]").first.click()

    cookies = {cookie["name"]: cookie for cookie in page.context.cookies()}
    theme = cookies.get("ba_theme")
    assert theme is not None
    assert theme["value"] in {"light", "dark"}
    assert theme["expires"] > 0
    assert theme["path"] == "/"
    assert theme["sameSite"] == "Lax"
    assert set(cookies) <= ALLOWED_COOKIES


def test_incomplete_locale_and_legacy_urls_redirect_to_english(page: Page) -> None:
    page.goto(f"{BASE_URL}/ru/legal/terms/", wait_until="domcontentloaded")
    assert page.url.endswith("/en/legal/terms/")
    assert page.locator("html").get_attribute("lang") == "en"

    page.goto(f"{BASE_URL}/legal/privacy/", wait_until="domcontentloaded")
    assert page.url.endswith("/en/legal/privacy/")


def test_footer_links_are_mobile_accessible(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE_URL}/en/", wait_until="domcontentloaded")

    terms = page.locator('[data-testid="footer-terms-link"]')
    privacy = page.locator('[data-testid="footer-privacy-link"]')
    terms.scroll_into_view_if_needed()
    assert terms.is_visible()
    assert privacy.is_visible()
    assert terms.get_attribute("href") == "/en/legal/terms/"
    assert privacy.get_attribute("href") == "/en/legal/privacy/"

    widths = page.evaluate(
        "() => ({scroll: document.documentElement.scrollWidth, inner: window.innerWidth})"
    )
    assert widths["scroll"] <= widths["inner"] + 1
    for locator in (terms, privacy):
        box = locator.bounding_box()
        assert box is not None
        assert box["x"] >= 0
        assert box["x"] + box["width"] <= 390


def test_registration_requires_both_checkboxes_and_saves_exact_versions(page: Page) -> None:
    login, nickname = _identity()
    _fill_registration(page, login, nickname)
    terms_version = page.locator('[data-testid="terms-version"]').inner_text().strip()
    privacy_version = page.locator('[data-testid="privacy-version"]').inner_text().strip()

    page.locator("[name=privacy_accepted]").check()
    page.locator("form button[type=submit]").click()
    page.wait_for_load_state("domcontentloaded")
    assert page.url.endswith("/en/auth/register/")
    assert page.locator("[name=terms_accepted]").evaluate(
        "element => element.required && !element.validity.valid"
    )
    assert page.locator('[data-testid="terms-version"]').inner_text().strip() == terms_version

    page.locator("[name=terms_accepted]").check()
    page.locator("[name=privacy_accepted]").uncheck()
    page.locator("form button[type=submit]").click()
    page.wait_for_load_state("domcontentloaded")
    assert page.url.endswith("/en/auth/register/")
    assert page.locator("[name=privacy_accepted]").evaluate(
        "element => element.required && !element.validity.valid"
    )

    page.locator("[name=terms_accepted]").check()
    page.locator("[name=privacy_accepted]").check()
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")

    stored = _acceptance_from_db(login)
    assert stored["terms"] == terms_version
    assert stored["privacy"] == privacy_version
    assert stored["accepted_at"]

    cookies = {cookie["name"]: cookie for cookie in page.context.cookies()}
    assert cookies["sessionid"]["httpOnly"] is True
    assert cookies["sessionid"]["secure"] is True
    assert cookies["csrftoken"]["secure"] is True
    assert set(cookies) <= ALLOWED_COOKIES


def test_metadata_sitemap_and_draft_signals(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/legal/terms/", wait_until="domcontentloaded")

    canonical = page.locator('link[rel="canonical"]').get_attribute("href")
    assert canonical == f"{BASE_URL}/en/legal/terms/"
    alternates = {
        element.get_attribute("hreflang") for element in page.locator('link[rel="alternate"]').all()
    }
    assert alternates == {"en", "x-default"}
    robots = page.locator('meta[name="robots"]').get_attribute("content")
    assert robots == "noindex,follow"

    english_sitemap = page.request.get(f"{BASE_URL}/en/sitemap.xml").text()
    german_sitemap = page.request.get(f"{BASE_URL}/de/sitemap.xml").text()
    assert "/legal/terms/" not in english_sitemap
    assert "/legal/privacy/" not in english_sitemap
    assert "/de/legal/" not in german_sitemap


def test_russian_registration_identifies_english_drafts_on_mobile(page: Page) -> None:
    page.set_viewport_size({"width": 320, "height": 720})
    page.goto(f"{BASE_URL}/ru/auth/register/", wait_until="domcontentloaded")
    assert page.get_by_test_id("legal-language-note").is_visible()
    assert page.get_by_test_id("registration-legal-draft").is_visible()
    for slug in ("terms", "privacy"):
        link = page.get_by_test_id(f"{slug}-link")
        footer = page.get_by_test_id(f"footer-{slug}-link")
        assert link.get_attribute("href") == f"/en/legal/{slug}/"
        assert link.get_attribute("hreflang") == "en"
        assert footer.get_attribute("href") == link.get_attribute("href")
        assert "(EN)" in footer.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_test_id("terms-link").click()
    assert page.get_by_test_id("legal-draft-banner").is_visible()


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_registration_links_and_cookie_table_at_320px(page: Page, lang: str) -> None:
    page.set_viewport_size({"width": 320, "height": 720})
    page.goto(f"{BASE_URL}/{lang}/auth/register/")
    for link in (
        page.get_by_test_id("terms-link"),
        page.get_by_test_id("privacy-link"),
        page.locator(".auth-page a[href*='/auth/login/']"),
    ):
        assert "underline" in link.evaluate("el => getComputedStyle(el).textDecorationLine")
    page.get_by_test_id("privacy-link").click()
    table = page.get_by_test_id("cookie-table")
    assert table.is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert table.evaluate("el => el.scrollWidth > el.clientWidth")
    table.focus()
    page.keyboard.press("ArrowRight")
    # Keep polling in Python. Playwright's string predicate uses eval under CSP.
    deadline = time.monotonic() + 3
    while table.evaluate("el => el.scrollLeft") == 0:
        assert time.monotonic() < deadline, "ArrowRight did not scroll the cookie table"
        page.wait_for_timeout(50)
    assert page.evaluate("window.scrollX") == 0
