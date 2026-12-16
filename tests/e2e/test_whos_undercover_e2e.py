"""Browser E2E for the Who's Undercover? Pass & Play cartridge.

Requires the dev stack and the game imported/published by the dev seed.
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
GAME_URL = f"{BASE_URL}/en/games/whos-undercover/play/"

pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip(
        "BA_E2E не включён; задайте BA_E2E=1 и BA_E2E_BASE_URL",
        allow_module_level=True,
    )


@pytest.fixture(scope="module")
def browser() -> Browser:
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            headless=True,
            args=["--host-resolver-rules=MAP whos-undercover.games.test 127.0.0.1"],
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


def _start_page(page: Page):
    page.goto(GAME_URL, wait_until="domcontentloaded")
    frame = page.frame_locator("#game-frame")
    expect(frame.locator("#setup-screen")).to_be_visible(timeout=15000)
    return frame


def test_setup_and_secret_card_fit_a_360px_phone(page: Page) -> None:
    page.set_viewport_size({"width": 360, "height": 740})
    frame = _start_page(page)
    expect(frame.locator("#start-game")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    assert frame.locator("#setup-screen").evaluate("el => el.scrollWidth <= el.clientWidth + 1")

    frame.locator("#start-game").click()
    frame.locator("#reveal-open").click()
    expect(frame.locator("#reveal-card")).to_be_visible()
    assert frame.locator("#reveal-card").evaluate("el => el.scrollWidth <= el.clientWidth + 1")


def test_russian_locale_reveals_a_role_and_projector_board(page: Page) -> None:
    page.goto(f"{BASE_URL}/ru/games/whos-undercover/play/", wait_until="domcontentloaded")
    frame = page.frame_locator("#game-frame")
    expect(frame.locator("#setup-screen")).to_be_visible(timeout=15000)
    expect(frame.locator("#setup-screen h1")).to_contain_text("Кто играет?")

    frame.locator("#start-game").click()
    frame.locator("#reveal-open").click()
    expect(frame.locator("#reveal-role")).to_be_visible()
    role = frame.locator("#reveal-role").inner_text()
    assert role in {"Мирный", "Под прикрытием", "Мистер Белый"}
    frame.locator("#reveal-hide").click()

    # Reveal the remaining cards, then check the public projector class.
    for _ in range(3):
        frame.locator("#reveal-open").click()
        frame.locator("#reveal-hide").click()
    expect(frame.locator("#board-screen")).to_be_visible()
    frame.locator("#projector-toggle").click()
    assert frame.locator("#app").evaluate("el => el.classList.contains('is-projector')")


def test_pass_and_play_round_keeps_secrets_and_reveals_winner(page: Page) -> None:
    frame = _start_page(page)
    undercover_name = None

    frame.locator("#start-game").click()
    expect(frame.locator("#reveal-screen")).to_be_visible()
    for _ in range(4):
        expect(frame.locator("#reveal-card")).to_be_hidden()
        frame.locator("#reveal-open").click()
        expect(frame.locator("#reveal-card")).to_be_visible()
        role = frame.locator("#reveal-role").inner_text()
        name = frame.locator("#reveal-player-label").inner_text()
        if role == "Undercover":
            undercover_name = name
        frame.locator("#reveal-hide").click()

    assert undercover_name is not None
    expect(frame.locator("#board-screen")).to_be_visible()
    expect(frame.locator("#speaker-name")).not_to_be_empty()
    for _ in range(4):
        frame.locator("#next-clue").click()
    expect(frame.locator("#start-vote")).to_be_visible()
    frame.locator("#start-vote").click()

    for _ in range(4):
        expect(frame.locator("#vote-handoff")).to_be_visible()
        frame.locator("#vote-open").click()
        expect(frame.locator("#vote-ballot")).to_be_visible()
        target = frame.locator("#vote-targets button", has_text=undercover_name)
        if target.is_disabled():
            target = frame.locator("#vote-targets button:not([disabled])").first
        target.click()
        frame.locator("#vote-confirm").click()

    expect(frame.locator("#gameover-screen")).to_be_visible(timeout=15000)
    expect(frame.locator("#winner-title")).to_have_text("Civilians win")
    expect(frame.locator("#final-roster")).to_contain_text("Undercover")
    expect(frame.locator("#play-again")).to_be_visible()


def test_player_fits_phone_and_rotation_without_restarting(page: Page) -> None:
    page.set_viewport_size({"width": 360, "height": 740})
    game = _start_page(page)
    player = page.locator("#game-frame")
    original = player.get_attribute("src")
    assert original
    game.locator("#start-game").click()
    game.locator("#reveal-open").click()
    expect(game.locator("#reveal-card")).to_be_visible()

    for width, height in [(360, 740), (740, 360), (320, 568)]:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")
        box = player.bounding_box()
        assert box is not None
        assert box["width"] >= width - 56 and box["height"] >= height - 56
        assert box["y"] + box["height"] <= height + 1
        assert box["x"] + box["width"] <= width + 1
        for link in (".player-back", ".player-catalog"):
            target = page.locator(link).bounding_box()
            assert target is not None and min(target["width"], target["height"]) >= 44
        expect(player).to_have_attribute("src", original)
        expect(game.locator("#reveal-card")).to_be_visible()

    with page.expect_response("**/api/v1/sessions/*/close") as closed:
        page.locator(".player-catalog").click()
    assert closed.value.status == 204
    page.wait_for_url("**/en/games/")


def test_fullscreen_returns_to_same_game(page: Page) -> None:
    game = _start_page(page)
    player = page.locator("#game-frame")
    original = player.get_attribute("src")
    assert original
    page.get_by_role("button", name="Enter fullscreen").click()
    leave = page.get_by_role("button", name="Exit fullscreen")
    expect(leave).to_be_visible()
    assert page.evaluate("document.fullscreenElement.id") == "player-shell"
    leave.click()
    expect(page.get_by_role("button", name="Enter fullscreen")).to_be_visible()
    assert page.evaluate("document.fullscreenElement") is None
    expect(player).to_have_attribute("src", original)
    expect(game.locator("#setup-screen")).to_be_visible()
    with page.expect_response("**/api/v1/sessions/*/close") as closed:
        page.locator(".player-back").click()
    assert closed.value.status == 204
    page.wait_for_url("**/en/games/whos-undercover/")


def test_failed_start_offers_a_fresh_attempt_without_fullscreen_support(page: Page) -> None:
    page.add_init_script("Object.defineProperty(document, 'fullscreenEnabled', {value: false})")
    page.route(
        "**/api/v1/sessions",
        lambda route: route.fulfill(status=429, json={"code": "E_RATE_LIMIT", "message": ""}),
        times=1,
    )
    page.goto(GAME_URL, wait_until="domcontentloaded")
    expect(page.locator("#player-fullscreen")).to_be_hidden()
    expect(page.locator("#player-status")).to_have_text("Could not start the game")
    expect(page.locator("#game-frame")).to_be_hidden()
    page.get_by_role("link", name="Try again").click()
    expect(page.frame_locator("#game-frame").locator("#setup-screen")).to_be_visible(timeout=20000)
    expect(page.locator(".player-retry")).to_be_hidden()


def test_reset_persists_and_removing_a_player_keeps_keyboard_focus(page: Page) -> None:
    page.set_viewport_size({"width": 320, "height": 568})
    frame = _start_page(page)
    names = frame.locator("#player-list input")
    default_name = names.first.input_value()
    frame.locator("#add-player").press("Enter")
    expect(names).to_have_count(5)
    frame.locator(".player-remove").last.press("Enter")
    expect(names).to_have_count(4)
    expect(names.last).to_be_focused()
    names.first.fill("Stella")
    frame.locator("#timer").select_option("30")

    def write(response):
        return response.url.endswith("/storage") and response.request.method == "PUT"

    with page.expect_response(write) as saved:
        frame.locator("#start-game").press("Enter")
    assert saved.value.ok
    page.reload(wait_until="domcontentloaded")
    expect(names.first).to_have_value("Stella", timeout=15000)
    expect(frame.locator("#timer")).to_have_value("30")
    with page.expect_response(write) as reset:
        frame.locator("#reset-settings").press("Enter")
    assert reset.value.ok
    page.reload(wait_until="domcontentloaded")
    expect(names.first).to_have_value(default_name, timeout=15000)
    expect(frame.locator("#timer")).to_have_value("60")


def test_balance_hint_tracks_local_roles(page: Page) -> None:
    frame = _start_page(page)
    frame.locator("#undercover-count").select_option("2")
    frame.locator("#start-game").click()
    expect(frame.locator("#setup-error")).to_contain_text("at least 5 players")
    frame.locator("#undercover-count").select_option("1")
    expect(frame.locator("#setup-error")).to_be_hidden()
    frame.locator("#start-game").click()
    expect(frame.locator("#reveal-open")).to_be_visible()
