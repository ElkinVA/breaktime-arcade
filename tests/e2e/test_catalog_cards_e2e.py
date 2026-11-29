"""Real-browser card experience: cover, clamp, Play, duration, hierarchy (§2.8)."""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
ROOT = Path(__file__).resolve().parents[2]
SEED_MARKER = "CARD_E2E_SEED="

pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip(
        "BA_E2E не включён; задайте BA_E2E=1 и BA_E2E_BASE_URL",
        allow_module_level=True,
    )

# 1x1 transparent PNG; the fixture only needs a real, loadable image file.
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nWQAAAAASUVORK5CYII="
)


def _compose_shell(script: str) -> subprocess.CompletedProcess[str]:
    docker = shutil.which("docker")
    assert docker is not None, "docker is required for the card E2E fixture"
    completed = subprocess.run(  # noqa: S603 - fixed local stack fixture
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
            f"Card E2E shell failed ({completed.returncode}):\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def _seed_card_fixture() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    data = {
        "suffix": suffix,
        "genre_code": f"e2ecard{suffix}",
        "genre_name_en": f"E2E Card Genre {suffix}",
        "genre_name_ru": f"E2E Жанр Карточек {suffix}",
        "cover_en_name": f"E2E Cover {suffix}",
        "cover_ru_name": f"E2E Обложка {suffix}",
        "long_en": ("Long card description " * 10)[:150],
        "long_ru": ("Длинное описание карточки " * 10)[:150],
    }
    seed_lines = [
        "import base64",
        "import hashlib",
        "import json",
        "from datetime import timedelta",
        "from django.core.files.base import ContentFile",
        "from django.utils import timezone",
        "from apps.catalog.models import (",
        "    Game, GameAsset, GameGenre, GameTranslation, GameVersion, Genre,",
        "    GenreTranslation,",
        ")",
        "from apps.i18n.models import Language",
        f"data = {data!r}",
        f"png = base64.b64decode({base64.b64encode(PNG_BYTES).decode()!r})",
        "en = Language.objects.get(code='en')",
        "ru = Language.objects.get(code='ru')",
        "genre = Genre.objects.create(code=data['genre_code'], sort_order=999)",
        "GenreTranslation.objects.create(genre=genre, language=en,",
        "    name=data['genre_name_en'], slug=f\"{data['genre_code']}-en\")",
        "GenreTranslation.objects.create(genre=genre, language=ru,",
        "    name=data['genre_name_ru'], slug=f\"{data['genre_code']}-ru\")",
        "seeded = {}",
        "assets = []",
        "def make_game(key, *, minutes, version=True, cover=False,",
        "              short_en='Short card description.', short_ru='Короткое описание.',",
        "              name_en=None, name_ru=None):",
        "    technical_id = f\"e2ecard{key}{data['suffix']}\"",
        "    slug = f\"e2e-card-{key}-{data['suffix']}\"",
        "    game = Game.objects.create(",
        "        technical_id=technical_id,",
        "        host_label=f\"e2e-card-{key}-{data['suffix']}\",",
        "        slug=slug,",
        "        primary_genre=genre,",
        "        status=Game.STATUS_PUBLISHED,",
        "        published_at=timezone.now() - timedelta(days=10, minutes=minutes),",
        "        estimated_play_minutes=minutes,",
        "    )",
        "    GameTranslation.objects.create(",
        "        game=game, language=en, name=name_en or f'Card {key}', slug=slug,",
        "        short_description=short_en, description=f'Full detail {key} en.',",
        "    )",
        "    GameTranslation.objects.create(",
        "        game=game, language=ru, name=name_ru or f'Карточка {key}',",
        "        slug=f'{slug}-ru', short_description=short_ru,",
        "        description=f'Полное описание {key} ru.',",
        "    )",
        "    if version:",
        "        digest = hashlib.sha256(technical_id.encode()).hexdigest()",
        "        game_version = GameVersion.objects.create(",
        "            game=game, semver='1.0.0', package_hash=digest, runtime_hash=digest,",
        "            sdk_version='1.2.0', size_bytes=1, manifest={'id': technical_id},",
        "            supported_languages=['en', 'ru'],",
        "        )",
        "        game.current_version = game_version",
        "        game.save(update_fields=['current_version'])",
        "    if cover:",
        "        asset = GameAsset(game=game, type=GameAsset.TYPE_COVER,",
        "            alt={'en': 'E2E card cover', 'ru': 'Обложка карточки E2E'},",
        "            width=1280, height=720)",
        "        asset.file.save(f'{technical_id}-cover.png', ContentFile(png), save=True)",
        "        assets.append(str(asset.file.path))",
        "    seeded[key] = {'id': str(game.pk), 'slug': slug, 'technical_id': technical_id,",
        "                   'version_id': str(game.current_version_id or '')}",
        "    return game",
        "make_game('cover', minutes=6, cover=True,",
        "          short_en=data['long_en'], short_ru=data['long_ru'],",
        "          name_en=data['cover_en_name'],",
        "          name_ru=data['cover_ru_name'])",
        "make_game('nocover', minutes=10)",
        "make_game('noversion', minutes=31, version=False)",
        "for minutes in (5, 16, 30):",
        "    make_game(f'm{minutes}', minutes=minutes)",
        "print(",
        f"    {SEED_MARKER!r} + json.dumps({{",
        "        'genre_id': str(genre.pk),",
        "        'genre_code': data['genre_code'],",
        "        'assets': assets,",
        "        **seeded,",
        "    })",
        ")",
    ]
    completed = _compose_shell("\n".join(seed_lines))
    for line in completed.stdout.splitlines():
        if line.startswith(SEED_MARKER):
            payload = json.loads(line[len(SEED_MARKER) :])
            flat: dict[str, str] = {}
            for key, value in payload.items():
                if isinstance(value, dict):
                    for nested_key, nested_value in value.items():
                        flat[f"{key}_{nested_key}"] = str(nested_value)
                else:
                    flat[str(key)] = str(value)
            return flat
    raise AssertionError(f"Card E2E fixture did not return identifiers: {completed.stdout}")


def _cleanup_card_fixture(seed: dict[str, str]) -> None:
    cleanup_lines = [
        "from pathlib import Path",
        "from apps.catalog.models import (",
        "    Game, GameAsset, GameGenre, GameTranslation, GameVersion, Genre,",
        "    GenreTranslation,",
        ")",
        "from apps.gameplay.models import GameSession, LeaderboardEntry",
        f"game_ids = [{seed['cover_id']!r}, {seed['nocover_id']!r}, {seed['noversion_id']!r},"
        f" {seed['m5_id']!r}, {seed['m16_id']!r}, {seed['m30_id']!r}]",
        f"genre_id = {seed['genre_id']!r}",
        "GameSession.objects.filter(game_id__in=game_ids).delete()",
        "LeaderboardEntry.objects.filter(game_id__in=game_ids).delete()",
        "for asset in GameAsset.objects.filter(game_id__in=game_ids):",
        "    try:",
        "        Path(asset.file.path).unlink(missing_ok=True)",
        "    except (OSError, ValueError):",
        "        pass",
        "    asset.delete()",
        "GameTranslation.objects.filter(game_id__in=game_ids).delete()",
        "GameGenre.objects.filter(game_id__in=game_ids).delete()",
        "fallback = Genre.objects.exclude(pk=genre_id).order_by('code').first()",
        "for game in Game.objects.filter(pk__in=game_ids):",
        "    game.current_version = None",
        "    if fallback is not None:",
        "        game.primary_genre = fallback",
        "    game.save(update_fields=['current_version', 'primary_genre'])",
        "GameVersion.objects.filter(game_id__in=game_ids).delete()",
        "for game in Game.objects.filter(pk__in=game_ids):",
        "    game.status = Game.STATUS_ARCHIVED",
        "    game.save(update_fields=['status'])",
        "GenreTranslation.objects.filter(genre_id=genre_id).delete()",
        "Genre.objects.filter(pk=genre_id).delete()",
        "print('CARD_E2E_CLEANUP=ok')",
    ]
    completed = _compose_shell("\n".join(cleanup_lines))
    if "CARD_E2E_CLEANUP=ok" not in completed.stdout:
        raise AssertionError(f"Card E2E cleanup did not confirm: {completed.stdout}")


@pytest.fixture(scope="module")
def card_seed() -> dict[str, str]:
    seed = _seed_card_fixture()
    try:
        yield seed
    finally:
        _cleanup_card_fixture(seed)


@pytest.fixture(scope="module")
def browser() -> Browser:
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            headless=True,
            args=[
                "--host-resolver-rules="
                "MAP portal.test 127.0.0.1, "
                "MAP whos-undercover.games.test 127.0.0.1, "
                "MAP whos-undercover-live.games.test 127.0.0.1"
            ],
        )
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


def _catalog_url(seed: dict[str, str], language: str = "en") -> str:
    return f"{BASE_URL}/{language}/games/?genre={seed['genre_code']}&sort=old"


def _card(page: Page, technical_id: str):
    return page.locator(f'[data-technical-id="{technical_id}"]')


def test_home_card_cover_opens_detail(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/", wait_until="domcontentloaded")
    card = page.locator('[data-technical-id="whos_undercover"]')
    expect(card).to_be_visible()
    card.locator('[data-testid="card-cover-link"]').click()
    page.wait_for_url("**/en/games/whos-undercover/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="game-cover"]')).to_be_visible()


def test_home_card_play_opens_real_runtime(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/", wait_until="domcontentloaded")
    play = page.locator('[data-technical-id="whos_undercover"] [data-testid="card-play"]')
    expect(play).to_be_visible()
    play.click()
    page.wait_for_url("**/en/games/whos-undercover/play/", wait_until="domcontentloaded")
    frame = page.frame_locator("#game-frame")
    expect(frame.locator("#entry-screen")).to_be_visible(timeout=30000)
    iframe_src = page.locator("#game-frame").get_attribute("src") or ""
    assert "/v/" in iframe_src


def test_cover_and_placeholder_cards_render(page: Page, card_seed: dict[str, str]) -> None:
    page.goto(_catalog_url(card_seed), wait_until="domcontentloaded")
    cover = _card(page, card_seed["cover_technical_id"]).locator('[data-testid="card-cover"]')
    expect(cover).to_be_visible()
    assert cover.evaluate("img => img.complete && img.naturalWidth > 0")

    placeholder = _card(page, card_seed["nocover_technical_id"]).locator(
        '[data-testid="card-cover-placeholder"]'
    )
    expect(placeholder).to_be_visible()
    assert (
        _card(page, card_seed["nocover_technical_id"]).locator('[data-testid="card-cover"]').count()
        == 0
    )


def test_no_version_card_has_no_play_link(page: Page, card_seed: dict[str, str]) -> None:
    page.goto(_catalog_url(card_seed), wait_until="domcontentloaded")
    card = _card(page, card_seed["noversion_technical_id"])
    expect(card).to_be_visible()
    assert card.locator('[data-testid="card-play"]').count() == 0
    expect(card.locator('[data-testid="card-cover-link"]')).to_have_attribute(
        "href", f"/en/games/{card_seed['noversion_slug']}/"
    )


def test_description_is_clamped_and_detail_keeps_full_text(
    page: Page, card_seed: dict[str, str]
) -> None:
    page.goto(_catalog_url(card_seed), wait_until="domcontentloaded")
    card = _card(page, card_seed["cover_technical_id"])
    description = card.locator('[data-testid="card-description"]')
    text = description.inner_text()
    assert text.endswith("…")
    assert len(text) <= 120
    assert len(description.evaluate("el => el.textContent")) <= 120
    card.locator("h2 a").click()
    page.wait_for_url(f"**/en/games/{card_seed['cover_slug']}/", wait_until="domcontentloaded")
    assert len(card_seed["long_en"]) > 120
    expect(page.locator("body")).to_contain_text(card_seed["long_en"])


def test_duration_boundary_labels(page: Page, card_seed: dict[str, str]) -> None:
    page.goto(_catalog_url(card_seed), wait_until="domcontentloaded")
    expected = {
        "m5_technical_id": "≤5 min",
        "cover_technical_id": ">5–15 min",
        "m16_technical_id": ">15–30 min",
        "m30_technical_id": ">30 min",
        "noversion_technical_id": ">30 min",
    }
    for key, label in expected.items():
        chip = _card(page, card_seed[key]).locator('[data-testid="card-duration"]')
        expect(chip).to_have_text(label)

    for bucket in ("short", "medium", "long", "epic"):
        page.goto(
            f"{BASE_URL}/en/games/?genre={card_seed['genre_code']}&duration={bucket}",
            wait_until="domcontentloaded",
        )
        assert page.locator('[data-testid="game-card"]').count() >= 1

    page.goto(
        f"{BASE_URL}/en/games/?genre={card_seed['genre_code']}&duration=short",
        wait_until="domcontentloaded",
    )
    assert _card(page, card_seed["m5_technical_id"]).count() == 1
    assert _card(page, card_seed["cover_technical_id"]).count() == 0


def test_en_ru_card_labels(page: Page, card_seed: dict[str, str]) -> None:
    page.goto(_catalog_url(card_seed, "ru"), wait_until="domcontentloaded")
    card = _card(page, card_seed["cover_technical_id"])
    expect(card.locator('[data-testid="card-play"]')).to_have_text("Играть")
    expect(card.locator('[data-testid="card-duration"]')).to_have_text(">5–15 мин")
    expect(card.locator('[data-testid="card-popularity-label"]')).to_have_text(
        "Популярность (30 дней)"
    )
    expect(card.locator("h2 a")).to_contain_text(card_seed["cover_ru_name"])

    page.goto(_catalog_url(card_seed, "en"), wait_until="domcontentloaded")
    card = _card(page, card_seed["cover_technical_id"])
    expect(card.locator('[data-testid="card-play"]')).to_have_text("Play")
    expect(card.locator('[data-testid="card-popularity-label"]')).to_have_text(
        "Popularity (30 days)"
    )


def test_home_genre_order_and_navigation(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/", wait_until="domcontentloaded")
    genres = page.locator('[data-testid="home-genres"]')
    popular = page.locator('[data-testid="home-popular"]')
    expect(genres).to_be_visible()
    assert genres.bounding_box()["y"] < popular.bounding_box()["y"]
    first = page.locator('[data-testid="home-genre-link"]').first
    href = first.get_attribute("href")
    first.click()
    page.wait_for_url(f"**{href}", wait_until="domcontentloaded")
    expect(page.locator("h1")).to_be_visible()


def test_keyboard_focus_reaches_card_actions(page: Page, card_seed: dict[str, str]) -> None:
    page.goto(_catalog_url(card_seed), wait_until="domcontentloaded")
    seen: set[str] = set()
    card_outline_widths: list[float] = []
    page.evaluate("document.body.focus()")
    for _ in range(120):
        page.keyboard.press("Tab")
        info = page.evaluate(
            "() => { const el = document.activeElement;"
            " const style = getComputedStyle(el);"
            " return {id: el?.getAttribute?.('data-testid'),"
            " inCard: Boolean(el?.closest?.('[data-testid=\"game-card\"]')),"
            " width: parseFloat(style.outlineWidth || '0')}; }"
        )
        if info["id"]:
            seen.add(info["id"])
            if info["inCard"]:
                card_outline_widths.append(info["width"])
        if {"card-cover-link", "card-play"} <= seen:
            break
    assert {"card-cover-link", "card-play"} <= seen
    assert any(width >= 2 for width in card_outline_widths)


@pytest.mark.parametrize(
    ("width", "expected_columns"),
    [(360, 1), (390, 1), (768, 2), (1280, 3), (1440, 3)],
)
def test_responsive_cards_have_no_overflow(
    page: Page, card_seed: dict[str, str], width: int, expected_columns: int
) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(_catalog_url(card_seed), wait_until="domcontentloaded")
    metrics = page.evaluate(
        "() => ({scroll: document.documentElement.scrollWidth,"
        " client: document.documentElement.clientWidth,"
        " lefts: [...document.querySelectorAll('[data-testid=\"game-card\"]')]"
        "   .map(el => Math.round(el.getBoundingClientRect().left))})"
    )
    assert metrics["scroll"] <= metrics["client"]
    assert len(set(metrics["lefts"])) == expected_columns
    play = _card(page, card_seed["cover_technical_id"]).locator('[data-testid="card-play"]')
    expect(play).to_be_visible()
