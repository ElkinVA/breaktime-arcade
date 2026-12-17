"""Exercise the published Neon Snake ZIP through the portal (make snake-seed)."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, Route, expect, sync_playwright

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip("BA_E2E is disabled", allow_module_level=True)


@pytest.fixture
def page(request: pytest.FixtureRequest) -> Iterator[Page]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            args=[
                "--host-resolver-rules=MAP neon-snake.games.test 127.0.0.1,"
                " MAP portal.test 127.0.0.1"
            ],
        )
        context = browser.new_context(ignore_https_errors=True, **getattr(request, "param", {}))
        try:
            yield context.new_page()
        finally:
            context.close()
            browser.close()


def test_guest_can_pause_finish_and_replay_in_a_fresh_session(page: Page) -> None:
    with page.expect_response("**/api/v1/sessions/*/activate") as first:
        page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    assert first.value.ok
    game = page.frame_locator("#game-frame")
    game.locator("#start-button").click()
    game.locator("#pause-button").click()
    expect(game.locator("#pause-screen")).to_be_visible()
    expect(game.locator("#pause-button")).to_have_attribute("aria-pressed", "true")

    # With no turns the snake reaches the wall, even if it eats along the way.
    with page.expect_response("**/api/v1/sessions/*/result") as result:
        game.locator("#resume-button").click()
    assert result.value.status == 403
    assert result.value.json()["code"] == "E_GUEST_FORBIDDEN"
    expect(game.locator("#your-score")).to_have_text(
        str(result.value.request.post_data_json["value"])
    )
    expect(game.locator("#result-status")).to_contain_text("not saved")
    expect(game.locator("#retry-submit-button")).to_be_hidden()

    with (
        page.expect_response(first.value.url.removesuffix("activate") + "close") as closed,
        page.expect_response("**/api/v1/sessions/*/activate") as second,
    ):
        game.locator("#play-again-button").click()
    assert closed.value.status == 204
    assert second.value.ok
    assert second.value.url != first.value.url
    expect(game.locator("#result-screen")).to_be_hidden()
    expect(game.locator("#hud")).to_be_visible()


@pytest.mark.parametrize(
    "page",
    [
        {"has_touch": True, "is_mobile": True, "viewport": {"width": w, "height": h}}
        for w, h in [(360, 740), (740, 360), (768, 1024), (1024, 768)]
    ],
    indirect=True,
    ids=["portrait", "landscape", "tablet-portrait", "tablet-landscape"],
)
def test_touch_pad_is_outside_the_playfield(page: Page) -> None:
    page.goto(f"{BASE_URL}/ru/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    game.locator("#start-button").tap()
    expect(game.locator("#touch-controls")).to_be_visible()
    assert game.locator("#game-canvas").evaluate(
        """canvas => {
            const board = canvas.getBoundingClientRect();
            const pad = document.querySelector("#touch-controls").getBoundingClientRect();
            const hud = document.querySelector("#hud").getBoundingClientRect();
            const pause = document.querySelector("#pause-button").getBoundingClientRect();
            return board.width > 0 && board.height > 0 &&
                (board.top >= hud.bottom || board.right <= hud.left) &&
                (board.top >= pause.bottom || board.right <= pause.left) &&
                pause.bottom <= pad.top &&
                (board.bottom <= pad.top || board.right <= pad.left) &&
                pad.right <= innerWidth && pad.bottom <= innerHeight;
        }"""
    )
    game.locator("#pause-button").tap()
    expect(game.locator("#pause-screen")).to_be_visible()


@pytest.mark.parametrize(
    "page",
    [{"has_touch": True, "is_mobile": True, "viewport": {"width": 360, "height": 740}}],
    indirect=True,
)
def test_mobile_guest_search_replay_and_exit_to_detail(page: Page) -> None:
    detail = f"{BASE_URL}/ru/games/neon-snake/"
    closes: list[str] = []
    page.on("request", lambda req: closes.append(req.url) if req.url.endswith("/close") else None)
    page.goto(f"{BASE_URL}/ru/", wait_until="domcontentloaded")
    page.get_by_test_id("home-catalog-cta").tap()
    # Pasting or using a mobile input method does not require a keyup.
    with page.expect_response("**/ru/games/?q=Neon*") as search:
        page.locator("#catalog-search").fill("Neon Snake")
    assert search.value.ok
    card = page.locator('[data-technical-id="neon_snake"]')
    card.get_by_test_id("card-cover-link").tap()
    expect(page).to_have_url(detail)
    expect(page.get_by_test_id("detail-genre")).to_have_text("Аркады")
    with page.expect_response("**/api/v1/sessions/*/activate") as first:
        page.get_by_test_id("detail-play").tap()
    assert first.value.ok
    game = page.frame_locator("#game-frame")
    with page.expect_response("**/api/v1/sessions/*/result") as result:
        game.locator("#start-button").tap()
    assert result.value.json()["code"] == "E_GUEST_FORBIDDEN"
    expect(game.locator("#your-score")).to_have_text(
        str(result.value.request.post_data_json["value"])
    )
    expect(game.locator("#result-status")).to_contain_text("не сохраняется")
    with page.expect_response("**/api/v1/sessions/*/activate") as second:
        game.locator("#play-again-button").tap()
    assert second.value.ok and second.value.url != first.value.url
    game.locator("#pause-button").tap()
    with page.expect_response("**/api/v1/sessions/*/close") as closed:
        game.locator("#pause-exit-button").tap()
    assert closed.value.status == 204
    expect(page).to_have_url(detail)
    expect(page.get_by_test_id("detail-play")).to_be_visible()
    assert closes == [r.value.url.removesuffix("activate") + "close" for r in (first, second)]


def test_exit_from_result_screen_returns_to_game(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    game.locator("#start-button").click()
    expect(game.locator("#result-status")).to_contain_text("not saved", timeout=20000)
    game.locator("#result-exit-button").click()
    expect(page).to_have_url(f"{BASE_URL}/en/games/neon-snake/")
    expect(page.get_by_test_id("detail-play")).to_be_visible()


def test_catalog_accepts_search_before_scripts_load(page: Page) -> None:
    delayed: list[Route] = []
    page.route("**/static/dist/vendor/htmx.min*.js", lambda route: delayed.append(route))
    page.goto(f"{BASE_URL}/ru/games/", wait_until="commit")
    search = page.locator("#catalog-search")
    search.fill("Neon Snake")
    assert page.evaluate("typeof window.htmx") == "undefined"
    with page.expect_response("**/ru/games/?q=Neon*") as response:
        delayed.pop().continue_()
    assert response.value.ok
    expect(page.locator('[data-technical-id="neon_snake"]')).to_be_visible()
    expect(search).to_have_value("Neon Snake")


def test_keyboard_pause_and_guest_results_keep_focus_on_visible_actions(page: Page) -> None:
    best_requests = []
    page.on(
        "request", lambda r: best_requests.append(r.url) if r.url.endswith("/me/best") else None
    )
    page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    sound = game.locator("#sound-toggle")
    expect(sound).to_be_visible(timeout=15000)
    initial = sound.get_attribute("aria-pressed")
    with page.expect_response(
        lambda r: r.url.endswith("/storage") and r.request.method == "PUT"
    ) as change:
        sound.press("Enter")
    assert change.value.ok
    page.reload(wait_until="domcontentloaded")
    expect(sound).to_have_attribute(
        "aria-pressed", "false" if initial == "true" else "true", timeout=15000
    )
    game.locator("#start-button").press("Enter")
    page.keyboard.press("Escape")
    expect(game.locator("#resume-button")).to_be_focused()
    page.keyboard.press("Tab")
    expect(game.locator("#restart-button")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Enter")
    expect(game.locator("#game-canvas")).to_be_focused()
    expect(game.locator("#result-status")).to_contain_text("not saved", timeout=20000)
    expect(game.locator("#play-again-button")).to_be_focused()
    assert not best_requests


def test_replay_of_stale_build_offers_fresh_player(page: Page) -> None:
    url = f"{BASE_URL}/en/games/neon-snake/play/"
    page.goto(url, wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    game.locator("#start-button").click()
    expect(game.locator("#result-status")).to_contain_text("not saved", timeout=20000)
    sent = []

    def stale_tab(route: Route) -> None:
        # Model a page from before a publish without changing the shared CI game.
        payload = route.request.post_data_json
        sent.append(payload.get("runtime_hash"))
        payload["runtime_hash"] = "0" * 64
        route.continue_(post_data=json.dumps(payload))

    page.route("**/api/v1/sessions", stale_tab, times=1)
    with page.expect_response("**/api/v1/sessions") as refused:
        game.locator("#play-again-button").click()
    assert refused.value.status == 409
    assert refused.value.json()["code"] == "E_GAME_UPDATED"
    assert sent == [game.locator("body").evaluate("() => location.pathname.split('/')[2]")]
    expect(page.locator(".player-retry")).to_be_focused()
    expect(page.locator("#game-frame")).to_be_hidden()
    page.locator(".player-retry").press("Enter")
    expect(game.locator("#start-button")).to_be_visible(timeout=15000)


def test_missing_runtime_after_activation_closes_session_and_offers_retry(page: Page) -> None:
    page.route("**/v/*/index.html", lambda route: route.fulfill(status=403, body=""), times=1)
    with page.expect_response("**/api/v1/sessions/*/close", timeout=40000) as closed:
        page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    assert closed.value.status == 204
    expect(page.locator(".player-retry")).to_be_focused()
    page.locator(".player-retry").click()
    game = page.frame_locator("#game-frame")
    expect(game.locator("#start-button")).to_be_visible(timeout=15000)


def test_back_to_player_starts_sdk_with_the_new_session(page: Page) -> None:
    """The previous child frame may be restored before host activation."""
    url = f"{BASE_URL}/en/games/neon-snake/play/"
    with page.expect_response("**/api/v1/sessions/*/activate") as first:
        page.goto(url, wait_until="domcontentloaded")
    assert first.value.ok
    start = page.frame_locator("#game-frame").locator("#start-button")
    expect(start).to_be_visible()
    # The portal's own exit deliberately replaces the history entry. Use a
    # regular navigation to exercise the browser's Back button instead.
    page.goto(f"{BASE_URL}/en/games/", wait_until="domcontentloaded")
    with page.expect_response("**/api/v1/sessions/*/activate") as second:
        page.go_back(wait_until="commit")
    assert second.value.ok and second.value.url != first.value.url
    expect(start).to_be_visible(timeout=12_000)
    start.click()
    expect(page.frame_locator("#game-frame").locator("#pause-button")).to_be_visible()
    with page.expect_response(second.value.url.removesuffix("activate") + "close") as closed:
        page.locator(".player-catalog").click()
    assert closed.value.status == 204


def test_interrupted_storage_body_reconciles_the_original_write(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    sound = page.frame_locator("#game-frame").locator("#sound-toggle")
    expect(sound).to_be_visible(timeout=15000)
    initial = sound.get_attribute("aria-pressed")
    writes = []
    committed = []

    def interrupt_first_reply(route: Route) -> None:
        request = route.request
        if request.method != "PUT":
            route.continue_()
            return
        writes.append((request.headers["if-match"], request.post_data_json))
        if len(writes) == 1:
            response = route.fetch()
            assert response.ok
            committed.append(response.json())
            route.fulfill(status=200, content_type="application/json", body='{"revision":')
        else:
            route.continue_()

    page.route("**/api/v1/games/*/storage", interrupt_first_reply)
    with page.expect_response(
        lambda r: len(writes) == 2 and r.url.endswith("/storage") and r.request.method == "GET"
    ) as confirmed:
        sound.click()
    assert writes[0] == writes[1]
    assert confirmed.value.ok
    assert confirmed.value.json() == committed[0]
    page.reload(wait_until="domcontentloaded")
    expect(sound).to_have_attribute(
        "aria-pressed", "false" if initial == "true" else "true", timeout=15000
    )
    assert len(writes) == 2


def test_reconnection_preserves_manual_pause_and_keyboard_focus(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    start = game.locator("#start-button")
    banner = game.locator("#network-banner")
    resume = game.locator("#resume-button")
    expect(start).to_be_visible(timeout=15000)
    page.context.set_offline(True)
    try:
        expect(banner).to_have_text("Offline")
        expect(start).to_be_disabled()
    finally:
        page.context.set_offline(False)
    start.press("Enter")
    page.keyboard.press("Escape")
    expect(resume).to_be_focused()
    assert game.locator("#game-canvas").evaluate(
        """canvas => {
            const hud = document.querySelector("#hud").getBoundingClientRect();
            return canvas.getBoundingClientRect().top >= hud.bottom;
        }"""
    )
    page.context.set_offline(True)
    try:
        expect(resume).to_be_disabled()
        expect(game.locator("#restart-button")).to_be_disabled()
        expect(game.locator("#pause-reason")).to_contain_text("offline")
    finally:
        page.context.set_offline(False)
    expect(banner).to_be_hidden()
    expect(resume).to_be_focused()
    expect(game.locator("#pause-reason")).not_to_contain_text("offline")
    page.keyboard.press("Enter")
    expect(game.locator("#game-canvas")).to_be_focused()
    expect(game.locator("#result-status")).to_contain_text("not saved", timeout=20000)


@pytest.mark.parametrize("first", ["blur", "offline"])
def test_automatic_pause_waits_for_focus_and_network(page: Page, first: str) -> None:
    page.goto(f"{BASE_URL}/ru/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    canvas = game.locator("#game-canvas")
    pause = game.locator("#pause-screen")
    game.locator("#start-button").click()
    # Use real offline events and dispatch only the iframe focus events. Switching
    # headless Chromium tabs does not reliably blur the original document.
    if first == "blur":
        canvas.evaluate("() => window.dispatchEvent(new Event('blur'))")
    page.context.set_offline(True)
    try:
        expect(game.locator("#network-banner")).to_have_text("Нет связи")
        expect(pause).to_be_visible()
        if first == "offline":
            canvas.evaluate("() => window.dispatchEvent(new Event('blur'))")
        else:
            canvas.evaluate("() => window.dispatchEvent(new Event('focus'))")
            expect(pause).to_be_visible()
    finally:
        page.context.set_offline(False)
    expect(game.locator("#network-banner")).to_be_hidden()
    if first == "offline":
        expect(pause).to_be_visible()
        canvas.evaluate("() => window.dispatchEvent(new Event('focus'))")
    expect(pause).to_be_hidden()
    expect(game.locator("#result-status")).to_contain_text("не сохраняется", timeout=20000)


def test_lost_activation_replies_do_not_exhaust_guest_sessions(page: Page) -> None:
    """Let the server commit three activations, then interrupt the replies."""
    targets: list[str] = []

    def truncate(route: Route) -> None:
        reply = route.fetch()
        assert reply.status == 200
        targets.append(route.request.url.removesuffix("activate") + "close")
        route.fulfill(status=200, content_type="application/json", body='{"context":')

    page.route("**/api/v1/sessions/*/activate", truncate, times=3)
    retry = page.locator(".player-retry")
    for attempt in range(3):
        with page.expect_response("**/api/v1/sessions/*/close") as closed:
            if attempt == 0:
                page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
            else:
                retry.click()
        assert closed.value.status == 204
        assert closed.value.url == targets[attempt]
        expect(page.locator("#player-status")).to_be_visible()
        expect(retry).to_be_visible()
    assert len(set(targets)) == 3
    with page.expect_response("**/api/v1/sessions/*/activate") as recovered:
        retry.click()
    assert recovered.value.status == 200
    last = recovered.value.url.removesuffix("activate") + "close"
    assert last not in targets
    expect(page.frame_locator("#game-frame").locator("#start-button")).to_be_visible(timeout=15000)
    with page.expect_response(last) as final:
        page.locator(".player-catalog").click()
    assert final.value.status == 204


def test_restart_from_pause_replaces_the_session_and_seed(page: Page) -> None:
    with page.expect_response("**/api/v1/sessions/*/activate") as first:
        page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    game.locator("#start-button").click()
    game.locator("#pause-button").click()
    expect(game.locator("#pause-screen")).to_be_visible()
    with (
        page.expect_response(first.value.url.removesuffix("activate") + "close") as closed,
        page.expect_response("**/api/v1/sessions/*/activate") as second,
    ):
        game.locator("#restart-button").click()
    assert closed.value.status == 204
    assert second.value.ok
    old = first.value.json()["context"]
    new = second.value.json()["context"]
    assert new["sessionId"] != old["sessionId"]
    assert new["seed"] != old["seed"]
    expect(game.locator("#game-canvas")).to_be_focused()
    expect(game.locator("#pause-screen")).to_be_hidden()


def test_delayed_scored_start_recovers_from_failed_activation(page: Page) -> None:
    attempts = 0

    def activate(route: Route) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            route.abort()
            return
        response = route.fetch()
        assert response.ok
        payload = response.json()
        # Exercise the scored start screen without a real account in this guest fixture.
        payload["context"]["mode"] = "user"
        route.fulfill(response=response, json=payload)

    page.route("**/api/v1/sessions/*/activate", activate)
    page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    start = game.locator("#start-button")
    expect(start).to_be_visible()
    page.wait_for_timeout(5500)
    start.click()
    expect(game.locator("#start-guest-notice")).to_contain_text("session has ended")
    expect(start).to_be_enabled()
    expect(game.locator("#pause-button")).to_be_hidden()
    start.click()
    expect(game.locator("#game-canvas")).to_be_focused()
    assert attempts == 3


def test_manual_pause_and_disconnect_share_one_heartbeat_interval(page: Page) -> None:
    with page.expect_response("**/api/v1/sessions/*/activate") as activation:
        page.goto(f"{BASE_URL}/en/games/neon-snake/play/", wait_until="domcontentloaded")
    game = page.frame_locator("#game-frame")
    game.locator("#start-button").click()
    game.locator("#pause-button").click()
    expect(game.locator("#pause-screen")).to_be_visible()
    page.context.set_offline(True)
    try:
        expect(game.locator("#resume-button")).to_be_disabled()
        page.wait_for_timeout(1200)
    finally:
        page.context.set_offline(False)
    expect(game.locator("#resume-button")).to_be_enabled()
    expect(game.locator("#pause-screen")).to_be_visible()
    url = activation.value.url.removesuffix("activate") + "heartbeat"
    with page.expect_response(url) as heartbeat:
        game.locator("#resume-button").click()
    assert heartbeat.value.status == 204
    sequence, paused = heartbeat.value.request.headers["x-ba-activity"].split(":")
    assert int(sequence) >= 1
    assert int(paused) >= 1100
    expect(game.locator("#result-status")).to_contain_text("not saved")
