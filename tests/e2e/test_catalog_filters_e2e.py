"""Real-browser catalog filter, search, HTMX and responsive checks (§2.8/§2.7)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
ROOT = Path(__file__).resolve().parents[2]
SEED_MARKER = "CATALOG_FILTER_E2E_SEED="

pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip(
        "BA_E2E не включён; задайте BA_E2E=1 и BA_E2E_BASE_URL",
        allow_module_level=True,
    )


def _compose_shell(script: str) -> subprocess.CompletedProcess[str]:
    docker = shutil.which("docker")
    assert docker is not None, "docker is required for the catalog filter E2E fixture"
    completed = subprocess.run(  # noqa: S603 - fixed local dev stack fixture
        [
            docker,
            "compose",
            "-f",
            "compose.yml",
            "-f",
            "compose.dev-lite.yml",
            "exec",
            "-T",
            "web",
            "python",
            "manage.py",
            "shell",
            "-c",
            script,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"Catalog filter E2E shell failed ({completed.returncode}):\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def _seed_filter_fixture() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    genre_code = f"e2efilter{suffix}"
    tag_code = f"e2etag{suffix}"
    data = {
        "suffix": suffix,
        "genre_code": genre_code,
        "tag_code": tag_code,
        "genre_name_en": f"E2E Filter Genre {suffix}",
        "genre_name_ru": f"E2E Жанр {suffix}",
        "game_a_name_en": f"E2E Filter Alpha {suffix}",
        "game_a_name_ru": f"E2E Фильтр Альфа {suffix}",
        "game_b_name_en": f"E2E Filter Beta {suffix}",
        "game_b_name_ru": f"E2E Фильтр Бета {suffix}",
        "game_a_slug": f"e2e-filter-alpha-{suffix}",
        "game_b_slug": f"e2e-filter-beta-{suffix}",
        "technical_a": f"e2efiltera{suffix}",
        "technical_b": f"e2efilterb{suffix}",
    }
    seed_lines = [
        "import hashlib",
        "import json",
        "from django.utils import timezone",
        "from apps.catalog.models import (",
        "    Game, GameTag, GameTranslation, GameVersion, Genre, GenreTranslation,",
        "    Tag, TagTranslation,",
        ")",
        "from apps.i18n.models import Language",
        f"data = {data!r}",
        "en = Language.objects.get(code='en')",
        "ru = Language.objects.get(code='ru')",
        "fallback_genre = Genre.objects.exclude(code=data['genre_code']).order_by('code').first()",
        "if fallback_genre is None:",
        "    raise RuntimeError('a non-fixture genre is required for teardown')",
        "genre = Genre.objects.create(code=data['genre_code'], sort_order=0)",
        "for language, name in (('en', data['genre_name_en']), ('ru', data['genre_name_ru'])):",
        "    GenreTranslation.objects.create(",
        "        genre=genre, language=Language.objects.get(code=language), name=name,",
        "        slug=f\"{data['genre_code']}-{language}\",",
        "    )",
        "tag = Tag.objects.create(code=data['tag_code'])",
        "for language, name in (('en', data['tag_code']), ('ru', data['tag_code'])):",
        "    TagTranslation.objects.create(",
        "        tag=tag, language=Language.objects.get(code=language), name=name,",
        "        slug=f\"{data['tag_code']}-{language}\",",
        "    )",
        "def make_game(key, *, mobile, minutes, languages, name_en, name_ru, slug):",
        "    game = Game.objects.create(",
        "        technical_id=data[f'technical_{key}'],",
        "        host_label=f\"e2e-filter-{key}-{data['suffix']}\",",
        "        slug=slug,",
        "        primary_genre=genre,",
        "        status=Game.STATUS_PUBLISHED,",
        "        published_at=timezone.now(),",
        "        mobile_support=mobile,",
        "        estimated_play_minutes=minutes,",
        "    )",
        "    GameTranslation.objects.create(",
        "        game=game, language=en, name=name_en, slug=slug,",
        "        short_description='Disposable filter fixture.',",
        "        description='Disposable filter fixture.',",
        "    )",
        "    GameTranslation.objects.create(",
        "        game=game, language=ru, name=name_ru, slug=f'{slug}-ru',",
        "        short_description='Одноразовая фикстура фильтра.',",
        "        description='Одноразовая фикстура фильтра.',",
        "    )",
        "    digest = hashlib.sha256(game.technical_id.encode()).hexdigest()",
        "    version = GameVersion.objects.create(",
        "        game=game, semver='1.0.0', package_hash=digest, runtime_hash=digest,",
        "        sdk_version='1.1.0', size_bytes=1, manifest={'id': game.technical_id},",
        "        supported_languages=list(languages),",
        "    )",
        "    game.current_version = version",
        "    game.save(update_fields=['current_version'])",
        "    return game",
        "alpha = make_game('a', mobile=False, minutes=20, languages=('en', 'ru'),",
        "                  name_en=data['game_a_name_en'], name_ru=data['game_a_name_ru'],",
        "                  slug=data['game_a_slug'])",
        "beta = make_game('b', mobile=True, minutes=5, languages=('en',),",
        "                 name_en=data['game_b_name_en'], name_ru=data['game_b_name_ru'],",
        "                 slug=data['game_b_slug'])",
        "GameTag.objects.create(game=alpha, tag=tag)",
        "print(",
        f"    {SEED_MARKER!r} + json.dumps({{",
        "        'genre_id': str(genre.pk),",
        "        'tag_id': str(tag.pk),",
        "        'alpha_id': str(alpha.pk),",
        "        'beta_id': str(beta.pk),",
        "        'alpha_version_id': str(alpha.current_version_id),",
        "        'beta_version_id': str(beta.current_version_id),",
        "        **data,",
        "    })",
        ")",
    ]
    completed = _compose_shell("\n".join(seed_lines))
    for line in completed.stdout.splitlines():
        if line.startswith(SEED_MARKER):
            payload = json.loads(line[len(SEED_MARKER) :])
            return {str(key): str(value) for key, value in payload.items()}
    raise AssertionError(
        f"Catalog filter E2E fixture did not return identifiers: "
        f"{completed.stdout}\n{completed.stderr}"
    )


def _cleanup_filter_fixture(seed: dict[str, str]) -> None:
    cleanup_lines = [
        "from apps.catalog.models import (",
        "    Game, GameGenre, GameTag, GameTranslation, GameVersion, Genre,",
        "    GenreTranslation, Tag, TagTranslation,",
        ")",
        "from apps.gameplay.models import GameSession",
        f"game_ids = [{seed['alpha_id']!r}, {seed['beta_id']!r}]",
        f"genre_id = {seed['genre_id']!r}",
        f"tag_id = {seed['tag_id']!r}",
        "GameSession.objects.filter(game_id__in=game_ids).delete()",
        "GameTranslation.objects.filter(game_id__in=game_ids).delete()",
        "GameTag.objects.filter(game_id__in=game_ids).delete()",
        "GameGenre.objects.filter(game_id__in=game_ids).delete()",
        "fallback_genre = Genre.objects.exclude(pk=genre_id).order_by('code').first()",
        "games = list(Game.objects.filter(pk__in=game_ids))",
        "for game in games:",
        "    game.current_version = None",
        "    if fallback_genre is not None:",
        "        game.primary_genre = fallback_genre",
        "    game.save(update_fields=['current_version', 'primary_genre'])",
        "GameVersion.objects.filter(pk__in=[",
        f"    {seed['alpha_version_id']!r}, {seed['beta_version_id']!r}",
        "]).delete()",
        "for game in games:",
        "    game.status = Game.STATUS_ARCHIVED",
        "    game.save(update_fields=['status'])",
        "TagTranslation.objects.filter(tag_id=tag_id).delete()",
        "Tag.objects.filter(pk=tag_id).delete()",
        "GenreTranslation.objects.filter(genre_id=genre_id).delete()",
        "Genre.objects.filter(pk=genre_id).delete()",
        "print('CATALOG_FILTER_E2E_CLEANUP=ok')",
    ]
    completed = _compose_shell("\n".join(cleanup_lines))
    if "CATALOG_FILTER_E2E_CLEANUP=ok" not in completed.stdout:
        raise AssertionError(f"Catalog filter E2E cleanup did not confirm: {completed.stdout}")


@pytest.fixture(scope="module")
def filter_seed() -> dict[str, str]:
    seed = _seed_filter_fixture()
    try:
        yield seed
    finally:
        _cleanup_filter_fixture(seed)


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


def _wait_for_query(page: Page, fragment: str) -> None:
    expect(page).to_have_url(re.compile(re.escape(fragment)))
    page.wait_for_load_state("networkidle")


def test_catalog_filter_form_search_and_empty_state(
    page: Page, filter_seed: dict[str, str]
) -> None:
    response = page.goto(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    assert response is not None and response.status == 200
    expect(page.locator('[data-testid="catalog-filters"]')).to_be_visible()
    expect(page.locator("#catalog-language")).to_be_visible()

    page.select_option("#catalog-genre", filter_seed["genre_code"])
    _wait_for_query(page, f"genre={filter_seed['genre_code']}")
    expect(page.get_by_role("link", name=filter_seed["game_a_name_en"], exact=True)).to_be_visible()
    expect(page.get_by_role("link", name=filter_seed["game_b_name_en"], exact=True)).to_be_visible()

    page.select_option("#catalog-language", "ru")
    _wait_for_query(page, "language=ru")
    expect(page.get_by_role("link", name=filter_seed["game_a_name_en"], exact=True)).to_be_visible()
    assert page.get_by_role("link", name=filter_seed["game_b_name_en"], exact=True).count() == 0

    page.locator("#catalog-search").press_sequentially("zzzz-no-match", delay=20)
    page.wait_for_timeout(700)
    expect(page.locator('[data-testid="catalog-search-empty"]')).to_be_visible()
    reset = page.locator('[data-testid="catalog-filter-reset"]')
    expect(reset).to_be_visible()
    reset.click()
    page.wait_for_url(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="catalog-filter-empty"]')).to_have_count(0)


def test_catalog_filter_htmx_and_browser_history(page: Page, filter_seed: dict[str, str]) -> None:
    page.goto(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    page.evaluate("window.__baFilterMarker = 'alive'")
    page.select_option("#catalog-genre", filter_seed["genre_code"])
    _wait_for_query(page, f"genre={filter_seed['genre_code']}")
    assert page.evaluate("window.__baFilterMarker") == "alive"

    page.select_option("#catalog-language", "ru")
    _wait_for_query(page, "language=ru")
    expect(page.get_by_role("link", name=filter_seed["game_a_name_en"], exact=True)).to_be_visible()

    page.go_back()
    page.wait_for_load_state("networkidle")
    assert "language=ru" not in page.url
    expect(page.locator("#catalog-genre")).to_have_value(filter_seed["genre_code"])
    expect(page.locator("#catalog-language")).to_have_value("")
    expect(page.get_by_role("link", name=filter_seed["game_a_name_en"], exact=True)).to_be_visible()

    page.go_forward()
    page.wait_for_load_state("networkidle")
    assert "language=ru" in page.url
    expect(page.locator("#catalog-genre")).to_have_value(filter_seed["genre_code"])
    expect(page.locator("#catalog-language")).to_have_value("ru")
    picker = page.locator("[data-language-picker]")
    summary = picker.locator("summary")
    summary.focus()
    page.keyboard.press("Enter")
    expect(picker).to_have_js_property("open", True)
    page.keyboard.press("Escape")
    expect(picker).to_have_js_property("open", False)
    expect(summary).to_be_focused()
    page.locator("[data-theme-toggle]").first.focus()
    theme = page.locator("html").get_attribute("data-theme")
    page.keyboard.press("Enter")
    expect(page.locator("html")).to_have_attribute("data-theme", re.compile("dark|light"))
    assert page.locator("html").get_attribute("data-theme") != theme
    page.locator("#catalog-sort").focus()
    page.keyboard.press("End")
    _wait_for_query(page, "sort=old")
    assert "language=ru" in page.url and f"genre={filter_seed['genre_code']}" in page.url
    expect(picker.locator("a").first).to_have_attribute("href", re.compile("sort=old"))


@pytest.mark.parametrize("width", [360, 390, 768, 1280])
def test_catalog_filter_layout_has_no_horizontal_overflow(
    page: Page, filter_seed: dict[str, str], width: int
) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{BASE_URL}/en/games/?language=en", wait_until="domcontentloaded")
    assert page.locator("#catalog-language").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


@pytest.mark.parametrize("failure", ["offline", "503"])
def test_catalog_retry_preserves_results(page: Page, failure: str) -> None:
    page.set_viewport_size({"width": 320, "height": 660})
    url = f"{BASE_URL}/en/games/"
    page.goto(url, wait_until="domcontentloaded")
    results = page.locator("#game-results")
    previous = results.inner_html()
    page.evaluate("window.catalogMarker = true")
    query = re.compile(r"/en/games/\?.*q=zz-retry-none")
    if failure == "offline":
        page.route(query, lambda route: route.abort(), times=1)
    else:
        page.route(query, lambda route: route.fulfill(status=503, body="Unavailable"), times=1)
    page.locator("#catalog-search").fill("zz-retry-none")
    error = page.locator("#catalog-error")
    expect(error).to_be_visible(timeout=15000)
    assert results.inner_html() == previous
    assert page.url == url
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_response(query) as retried:
        page.locator("#catalog-retry").click()
    assert retried.value.ok
    expect(error).to_be_hidden()
    expect(page.get_by_test_id("catalog-search-empty")).to_be_visible()
    expect(page.locator("#catalog-search")).to_have_value("zz-retry-none")
    expect(page).to_have_url(query)
    assert page.evaluate("window.catalogMarker")
    assert results.get_attribute("aria-busy") is None


def test_detail_return_keeps_only_catalog_filters(page: Page, filter_seed: dict[str, str]) -> None:
    catalog = f"{BASE_URL}/en/games/"
    page.goto(catalog + "?ignoreme=yes", wait_until="domcontentloaded")
    page.select_option("#catalog-genre", filter_seed["genre_code"])
    _wait_for_query(page, f"genre={filter_seed['genre_code']}")
    page.select_option("#catalog-language", "ru")
    _wait_for_query(page, "language=ru")
    page.get_by_role("link", name=filter_seed["game_a_name_en"], exact=True).click()
    back = page.locator("[data-catalog-return]")
    expect(back).to_have_attribute("href", re.compile(r"language=ru"))
    back.click()
    expect(page.locator("#catalog-genre")).to_have_value(filter_seed["genre_code"])
    expect(page.locator("#catalog-language")).to_have_value("ru")
    assert "ignoreme" not in page.url
    page.goto(
        catalog + filter_seed["game_a_slug"] + "/", referer=catalog + "?tag=a&tag=b&ignoreme=1"
    )
    expect(back).to_have_attribute("href", "/en/games/?tag=a&tag=b")
    page.goto(
        catalog + filter_seed["game_a_slug"] + "/",
        referer="https://other.example/en/games/?q=other",
    )
    expect(back).to_have_attribute("href", "/en/games/")


def test_catalog_history_cache_miss_restores_whole_page(
    page: Page, filter_seed: dict[str, str]
) -> None:
    page.goto(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    page.select_option("#catalog-genre", filter_seed["genre_code"])
    _wait_for_query(page, f"genre={filter_seed['genre_code']}")
    page.select_option("#catalog-language", "ru")
    _wait_for_query(page, "language=ru")
    page.evaluate("sessionStorage.removeItem('htmx-history-cache')")
    with page.expect_response(
        lambda r: r.request.headers.get("hx-history-restore-request") == "true"
    ) as restore:
        page.go_back()
    assert restore.value.status == 200
    expect(page.locator("#catalog-genre")).to_have_value(filter_seed["genre_code"])
    expect(page.locator("#catalog-language")).to_have_value("")
    expect(page.locator("header .portal-brand")).to_be_visible()
    expect(page.locator("footer")).to_be_visible()
    expect(page.get_by_role("link", name=filter_seed["game_b_name_en"], exact=True)).to_be_visible()


def test_back_during_search_delay_keeps_forward_history(page: Page) -> None:
    url = f"{BASE_URL}/en/games/"
    page.goto(url, wait_until="domcontentloaded")
    search = page.locator("#catalog-search")
    search.fill("first-search")
    _wait_for_query(page, "q=first-search")
    first = page.url
    # Send input and navigate in the same task so slow test hosts cannot
    # run the debounce timer between two Playwright calls.
    search.evaluate(
        """input => {
            window.catalogRequests = 0;
            document.addEventListener("htmx:beforeRequest", event => {
                if (event.detail.target?.id === "game-results") window.catalogRequests++;
            });
            input.value = "second-search";
            input.dispatchEvent(new Event("input", { bubbles: true }));
            history.back();
        }"""
    )
    expect(search).to_have_value("")
    # Wait past the 400 ms debounce before exercising Forward.
    page.evaluate("() => new Promise(resolve => setTimeout(resolve, 600))")
    assert page.evaluate("window.catalogRequests") == 0
    expect(page).to_have_url(url)
    page.go_forward()
    expect(page).to_have_url(first)
    expect(search).to_have_value("first-search")
    search.fill("third-search")
    _wait_for_query(page, "q=third-search")


def test_catalog_search_waits_for_ime_commit(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    search = page.locator("#catalog-search")
    search.focus()
    requests: list[str] = []
    page.on("request", lambda r: requests.append(r.url) if r.resource_type == "xhr" else None)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.imeSetComposition", {"text": "にほん", "selectionStart": 3, "selectionEnd": 3})
    expect(search).to_have_value("にほん")
    page.evaluate("() => new Promise(resolve => setTimeout(resolve, 600))")
    assert not requests
    cdp.send("Input.insertText", {"text": "日本"})
    expect(search).to_have_value("日本")
    _wait_for_query(page, "q=%E6%97%A5%E6%9C%AC")
    assert len(requests) == 1
