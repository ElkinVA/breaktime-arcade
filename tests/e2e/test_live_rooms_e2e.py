"""Two-browser Live Room E2E for Who's Undercover? Live.

By default the test uses ``whos_undercover_live`` imported/published by
``make undercover-live-seed``. Set ``BA_E2E_LIVE_GAME_SLUG`` and
``BA_E2E_LIVE_GAME_ORIGIN`` to run against a disposable current-source game
created by ``tests/e2e/seed_live_room.py``. Each player uses an independent
browser context and therefore an independent portal identity/session.
"""

from __future__ import annotations

import contextlib
import os
import re

import pytest
from playwright.sync_api import Browser, BrowserContext, FrameLocator, Page, expect, sync_playwright

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
LIVE_GAME_SLUG = os.environ.get("BA_E2E_LIVE_GAME_SLUG", "whos-undercover-live")
GAME_ORIGIN = os.environ.get("BA_E2E_LIVE_GAME_ORIGIN", "whos-undercover-live.games.test")
GAME_URL = f"{BASE_URL}/en/games/{LIVE_GAME_SLUG}/play/"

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
            args=[f"--host-resolver-rules=MAP {GAME_ORIGIN} 127.0.0.1, MAP portal.test 127.0.0.1"],
        )
        yield instance
        instance.close()


def _context(browser: Browser) -> BrowserContext:
    return browser.new_context(
        ignore_https_errors=True,
        viewport={"width": 1100, "height": 900},
    )


def _open_player(browser: Browser) -> tuple[BrowserContext, Page, FrameLocator]:
    context = _context(browser)
    page = context.new_page()
    page.goto(GAME_URL, wait_until="domcontentloaded")
    frame = page.frame_locator("#game-frame")
    expect(frame.locator("#entry-screen")).to_be_visible(timeout=20000)
    return context, page, frame


def _wait_for_frame(frame: FrameLocator, selector: str, timeout: int = 20000) -> None:
    expect(frame.locator(selector)).to_be_visible(timeout=timeout)


def _wait_for_each(
    pages: list[Page], frames: list[FrameLocator], selector: str, timeout: int = 20000
) -> None:
    # Bring each tab to the foreground before waiting: a background tab is
    # allowed to pause polling, and its next visibilitychange refresh updates it.
    for page, frame in zip(pages, frames, strict=True):
        page.bring_to_front()
        _wait_for_frame(frame, selector, timeout)


def _click_ready_until_start_enabled(
    frames: list[FrameLocator], host: FrameLocator, wait_page: Page
) -> None:
    for _ in range(6):
        if host.locator("#lobby-start").is_enabled():
            return
        for frame in frames[1:]:
            button = frame.locator("#lobby-ready")
            if button.is_visible() and button.is_enabled() and button.inner_text() == "I'm ready":
                button.click()
        wait_page.wait_for_timeout(900)
    expect(host.locator("#lobby-start")).to_be_enabled(timeout=15000)


def _setup_players(
    browser: Browser,
    names: list[str],
    *,
    undercover_count: int = 1,
    mr_white: bool = False,
) -> tuple[list[BrowserContext], list[Page], list[FrameLocator], list[str], list[str], list[str]]:
    contexts: list[BrowserContext] = []
    pages: list[Page] = []
    frames: list[FrameLocator] = []
    for _ in names:
        context, page, frame = _open_player(browser)
        contexts.append(context)
        pages.append(page)
        frames.append(frame)

    host = frames[0]
    host.locator("#create-name").fill(names[0])
    host.locator("#create-max").select_option(str(len(names)))
    host.locator("#create-undercover").select_option(str(undercover_count))
    if mr_white:
        host.locator("#create-mrwhite").check(force=True)
    host.locator("#create-room").click()
    _wait_for_frame(host, "#lobby-screen")
    code = host.locator("#lobby-code").inner_text()

    for index, frame in enumerate(frames[1:], start=1):
        frame.locator("#join-code").fill(code)
        frame.locator("#join-name").fill(names[index])
        frame.locator("#join-room").click()
        _wait_for_frame(frame, "#lobby-screen")

    _click_ready_until_start_enabled(frames, host, pages[0])
    host.locator("#lobby-start").click()
    _wait_for_each(pages, frames, "#reveal-screen")

    roles: list[str] = []
    words: list[str] = []
    for frame in frames:
        roles.append(frame.locator("#reveal-role").inner_text())
        words.append(frame.locator("#reveal-word").inner_text())
        # Only the viewer's own role/word is rendered here.
        assert roles[-1] in {"Civilian", "Undercover", "Mr. White"}
    for index, frame in enumerate(frames):
        visible = frame.locator("#reveal-screen").inner_text()
        for other, word in enumerate(words):
            if other == index or roles[other] == roles[index] or word in {"", "—"}:
                continue
            pattern = rf"(?<!\w){re.escape(word)}(?!\w)"
            assert re.search(pattern, visible, re.IGNORECASE) is None, (
                f"player {index} can see another player's word"
            )
    return contexts, pages, frames, names, roles, words


def _setup_four_players(
    browser: Browser,
) -> tuple[list[BrowserContext], list[Page], list[FrameLocator], list[str], list[str], list[str]]:
    return _setup_players(browser, ["Host", "G1", "G2", "G3"])


def _ack_reveal_and_wait_for_clues(
    pages: list[Page], frames: list[FrameLocator], wait_page: Page
) -> None:
    for page, frame in zip(pages, frames, strict=True):
        page.bring_to_front()
        button = frame.locator("#reveal-ack")
        if button.is_visible() and button.is_enabled():
            button.click()
        wait_page.wait_for_timeout(450)
    # The server may reject a stale ack while other players are acking;
    # retry the UI action until the public phase moves on.
    for _ in range(8):
        if all(frame.locator("#clues-screen").is_visible() for frame in frames):
            break
        for page, frame in zip(pages, frames, strict=True):
            page.bring_to_front()
            button = frame.locator("#reveal-ack")
            if button.is_visible() and button.is_enabled():
                with contextlib.suppress(Exception):
                    button.click()
        wait_page.wait_for_timeout(500)
    _wait_for_each(pages, frames, "#clues-screen")


def _advance_clues_to_vote(
    pages: list[Page], host: FrameLocator, frames: list[FrameLocator], wait_page: Page
) -> None:
    for _ in range(8):
        if all(frame.locator("#vote-screen").is_visible() for frame in frames):
            break
        pages[0].bring_to_front()
        button = host.locator("#clues-next")
        if button.is_visible() and button.is_enabled():
            button.click()
        wait_page.wait_for_timeout(700)
    _wait_for_each(pages, frames, "#vote-screen")


def _cast_votes(
    pages: list[Page],
    frames: list[FrameLocator],
    wait_page: Page,
    targets: list[str],
) -> None:
    for page, target, frame in zip(pages, targets, frames, strict=True):
        page.bring_to_front()
        for _ in range(12):
            if not frame.locator("#vote-screen").is_visible():
                break
            if frame.locator("#vote-self").is_visible():
                break
            button = frame.locator("#vote-targets button", has_text=target)
            if button.is_visible() and button.is_enabled():
                button.click()
            wait_page.wait_for_timeout(800)


def test_four_players_reveal_privately_and_civilians_win(browser: Browser) -> None:
    contexts: list[BrowserContext] = []
    pages: list[Page] = []
    try:
        contexts, pages, frames, names, roles, words = _setup_four_players(browser)
        undercover = roles.index("Undercover")
        assert words[undercover] != words[(undercover + 1) % len(words)]

        # Reconnect one guest through the same portal context. SDK storage
        # restores the room id and the server re-delivers the same private role.
        pages[1].close()
        reconnected = contexts[1].new_page()
        reconnected.goto(GAME_URL, wait_until="domcontentloaded")
        reconnect_frame = reconnected.frame_locator("#game-frame")
        reconnected.bring_to_front()
        _wait_for_frame(reconnect_frame, "#reveal-screen")
        assert reconnect_frame.locator("#reveal-role").inner_text() == roles[1]
        expect(reconnect_frame.locator("#reveal-word")).to_have_text(words[1])
        frames[1] = reconnect_frame
        pages[1] = reconnected

        _ack_reveal_and_wait_for_clues(pages, frames, pages[0])
        _advance_clues_to_vote(pages, frames[0], frames, pages[0])

        targets = [
            names[(index + 1) % len(names)] if index == undercover else names[undercover]
            for index in range(len(names))
        ]
        _cast_votes(pages, frames, pages[0], targets)

        _wait_for_each(pages, frames, "#over-screen")
        expect(frames[0].locator("#over-title")).to_have_text("Civilians win")
        expect(frames[0].locator("#over-players")).to_contain_text("Undercover")
        expect(frames[0].locator("#over-civilian")).not_to_have_text("—")

        # Replay keeps the same table and deals a fresh round.
        for _ in range(4):
            pages[0].bring_to_front()
            if frames[0].locator("#reveal-screen").is_visible():
                break
            if frames[0].locator("#over-restart").is_visible():
                frames[0].locator("#over-restart").click()
            pages[0].wait_for_timeout(700)
        _wait_for_each(pages, frames, "#reveal-screen")
        for frame in frames:
            assert frame.locator("#reveal-role").inner_text() in {
                "Civilian",
                "Undercover",
                "Mr. White",
            }
    finally:
        for context in contexts:
            context.close()


def test_tied_vote_starts_the_next_round(browser: Browser) -> None:
    contexts: list[BrowserContext] = []
    pages: list[Page] = []
    try:
        contexts, pages, frames, _, _, _ = _setup_four_players(browser)
        _ack_reveal_and_wait_for_clues(pages, frames, pages[0])
        _advance_clues_to_vote(pages, frames[0], frames, pages[0])

        # Host and G2 vote for G1; G1 and G3 vote for G2: a true 2:2 tie.
        _cast_votes(pages, frames, pages[0], ["G1", "G2", "G1", "G2"])
        _wait_for_each(pages, frames, "#result-screen")
        expect(frames[0].locator("#result-title")).to_have_text("Tie — nobody leaves this round.")

        for _ in range(4):
            pages[0].bring_to_front()
            if frames[0].locator("#clues-screen").is_visible():
                break
            if frames[0].locator("#result-next").is_visible():
                frames[0].locator("#result-next").click()
            pages[0].wait_for_timeout(700)
        _wait_for_each(pages, frames, "#clues-screen")
        expect(frames[0].locator("#clues-round")).to_have_text("Round 2")
    finally:
        for context in contexts:
            context.close()


def test_caught_mr_white_can_steal_the_game(browser: Browser) -> None:
    contexts: list[BrowserContext] = []
    pages: list[Page] = []
    try:
        contexts, pages, frames, names, roles, words = _setup_players(
            browser,
            ["Host", "G1", "G2", "G3", "MW"],
            mr_white=True,
        )
        mr_index = roles.index("Mr. White")
        civilian_word = next(
            word for role, word in zip(roles, words, strict=True) if role == "Civilian"
        )
        _ack_reveal_and_wait_for_clues(pages, frames, pages[0])
        _advance_clues_to_vote(pages, frames[0], frames, pages[0])

        # Everyone except Mr. White votes for Mr. White; Mr. White cannot vote
        # for himself, so the table still reaches a majority.
        fallback = names[0] if mr_index != 0 else names[1]
        targets = [
            fallback if index == mr_index else names[mr_index] for index in range(len(names))
        ]
        _cast_votes(pages, frames, pages[0], targets)

        _wait_for_each(pages, frames, "#mrwhite-screen")
        mrwhite = frames[mr_index]
        expect(mrwhite.locator("#mrwhite-form")).to_be_visible()
        pages[mr_index].bring_to_front()
        pages[0].wait_for_timeout(1200)
        mrwhite.locator("#mrwhite-guess").fill(civilian_word)

        for _ in range(8):
            if frames[0].locator("#over-screen").is_visible():
                break
            if not mrwhite.locator("#mrwhite-form").is_visible():
                break
            # Re-fill each attempt so the test is also stable against an older
            # published runtime that cleared the input on every poll.
            mrwhite.locator("#mrwhite-guess").fill(civilian_word)
            button = mrwhite.locator("#mrwhite-submit")
            if button.is_visible() and button.is_enabled():
                button.click()
            pages[0].wait_for_timeout(700)
        _wait_for_each(pages, frames, "#over-screen")
        expect(frames[0].locator("#over-title")).to_have_text("Mr. White wins")
        expect(frames[0].locator("#over-reason")).to_have_text("Mr. White guessed the word.")
        expect(frames[0].locator("#over-civilian")).to_have_text(civilian_word)
    finally:
        for context in contexts:
            context.close()


def test_host_loss_requires_the_real_120_second_window(browser: Browser) -> None:
    contexts: list[BrowserContext] = []
    pages: list[Page] = []
    try:
        contexts, pages, frames, _, _, _ = _setup_four_players(browser)
        _ack_reveal_and_wait_for_clues(pages, frames, pages[0])

        # A guest cannot take over while the host is still within the window.
        pages[1].bring_to_front()
        frames[1].locator("#claim-host").click()
        pages[1].wait_for_timeout(900)
        expect(frames[1].locator("#claim-host")).to_be_visible()
        expect(frames[1].locator("#clues-next")).to_be_hidden()

        # Close the host tab, not the browser context: the identity survives
        # for the later reconnect while its last_seen_at stops advancing.
        pages[0].close()
        pages[1].bring_to_front()
        pages[1].wait_for_timeout(125_000)

        # Two guests attempt the takeover; the server lock must leave exactly
        # one host and the other attempt must be rejected.
        pages[1].bring_to_front()
        frames[1].locator("#claim-host").click()
        pages[2].bring_to_front()
        frames[2].locator("#claim-host").click()
        for _ in range(10):
            if any(frame.locator("#clues-next").is_visible() for frame in frames[1:]):
                break
            pages[1].bring_to_front()
            pages[1].wait_for_timeout(700)
        hosts = [frame for frame in frames[1:] if frame.locator("#clues-next").is_visible()]
        assert len(hosts) == 1
        assert (
            frames[1].locator("#claim-host").is_visible()
            != frames[2].locator("#claim-host").is_visible()
        )

        # The old host returns with its identity but without host powers.
        returned = contexts[0].new_page()
        returned.goto(GAME_URL, wait_until="domcontentloaded")
        returned_frame = returned.frame_locator("#game-frame")
        returned.bring_to_front()
        _wait_for_frame(returned_frame, "#clues-screen")
        expect(returned_frame.locator("#clues-next")).to_be_hidden()
        expect(returned_frame.locator("#claim-host")).to_be_visible()
    finally:
        for context in contexts:
            context.close()


def test_live_retry_restores_same_room_and_failed_leave_keeps_membership(browser: Browser) -> None:
    context, page, frame = _open_player(browser)
    errors = []
    page.on("pageerror", lambda error: errors.append(error.name))
    try:
        page.set_viewport_size({"width": 360, "height": 740})
        expect(frame.locator("#live-connection")).to_have_text("Not in a room")
        frame.locator("#create-name").fill("Reconnect")
        with page.expect_response(
            lambda response: (
                response.request.method == "PUT"
                and response.url.endswith("/storage")
                and "whos_undercover.live.room" in (response.request.post_data or "")
                and response.ok
            )
        ):
            frame.locator("#create-room").click()
        _wait_for_frame(frame, "#lobby-screen")
        code = frame.locator("#lobby-code").inner_text()
        assert code

        # Simulate loss of the response during re-entry, including the portal's retries.
        room_state = re.compile(r"/api/v1/rooms/[a-f0-9-]+$")
        page.route(room_state, lambda route: route.abort())
        page.reload(wait_until="domcontentloaded")
        _wait_for_frame(frame, "#retry-restore")
        expect(frame.locator("#entry-screen")).to_be_hidden()
        expect(frame.locator("#live-connection")).to_have_attribute("data-state", "offline")
        page.unroute(room_state)
        with page.expect_response(room_state) as restored:
            frame.locator("#retry-restore").evaluate("(b) => { b.click(); b.click(); }")
        assert restored.value.ok
        _wait_for_frame(frame, "#lobby-screen")
        expect(frame.locator("#lobby-code")).to_have_text(code)
        expect(frame.locator("#lobby-players li")).to_have_count(1)
        expect(frame.locator("#lobby-count")).to_have_text("1 player")

        # An unconfirmed leave must not discard the room or the saved key.
        leave = "**/api/v1/rooms/*/leave"
        page.route(leave, lambda route: route.abort())
        frame.locator("#leave-room").click()
        expect(frame.locator("#live-error")).to_contain_text("Could not confirm")
        expect(frame.locator("#lobby-screen")).to_be_visible()
        page.unroute(leave)
        page.reload(wait_until="domcontentloaded")
        _wait_for_frame(frame, "#lobby-screen")
        expect(frame.locator("#lobby-code")).to_have_text(code)
        with page.expect_response(leave) as left:
            frame.locator("#leave-room").click()
        assert left.value.status == 204
        _wait_for_frame(frame, "#entry-screen")
        expect(frame.locator("#live-connection")).to_have_attribute("data-state", "idle")
        assert not errors
    finally:
        context.close()


def test_live_expired_room_clears_saved_key_and_resets_entry(browser: Browser) -> None:
    context = _context(browser)
    try:
        page = context.new_page()
        page.set_viewport_size({"width": 320, "height": 568})
        storage = "**/api/v1/games/*/storage"
        room_id = "a3f4ff6d-bb25-46f5-b7a1-552390ac68fe"
        page.route(
            storage,
            lambda route: route.fulfill(
                json={"data": {"whos_undercover.live.room": room_id}, "revision": 1}
            ),
            times=1,
        )
        page.route(
            f"**/api/v1/rooms/{room_id}",
            lambda route: route.fulfill(status=404, json={"code": "E_ROOM_NOT_FOUND"}),
        )
        with page.expect_response(
            lambda response: (
                response.url.endswith("/storage")
                and response.request.method == "PUT"
                and response.ok
            )
        ) as cleared:
            page.goto(GAME_URL.replace("/en/", "/ru/"), wait_until="domcontentloaded")
            frame = page.frame_locator("#game-frame")
            _wait_for_frame(frame, "#entry-screen")
            expect(frame.locator("#live-error")).to_have_text("Комната закрыта.")
            expect(frame.locator("#live-connection")).to_have_text("Вне комнаты")
            expect(frame.locator("#create-max option:checked")).to_have_text("8")
            expect(frame.locator("#retry-restore")).to_be_hidden()
        assert "whos_undercover.live.room" not in cleared.value.request.post_data_json
    finally:
        context.close()


def test_guest_reconnect_preserves_ready_seat_and_host(browser: Browser) -> None:
    """A failed poll and a reload must not duplicate a guest or reset readiness."""
    host_ctx, host_page, host = _open_player(browser)
    try:
        guest_ctx, page, guest = _open_player(browser)
        try:
            page.set_viewport_size({"width": 320, "height": 660})
            host.locator("#create-name").fill("Host")
            host.locator("#create-room").click()
            _wait_for_frame(host, "#lobby-screen")
            code = host.locator("#lobby-code").inner_text()
            guest.locator("#join-code").fill(code)
            guest.locator("#join-name").fill("ReturningGuest")
            guest.locator("#join-room").click()
            _wait_for_frame(guest, "#lobby-screen")
            expect(guest.locator("#lobby-hint")).to_contain_text("4")
            guest.locator("#lobby-ready").click()
            expect(guest.locator("#lobby-ready")).to_have_text("Not ready", timeout=15000)
            guest.locator("#claim-host").click()
            expect(guest.locator("#live-error")).to_contain_text("2 minutes", timeout=15000)
            connection = guest.locator("#live-connection")
            expect(connection).to_have_attribute("data-state", "online")
            assert connection.evaluate("el => el.getBoundingClientRect().left >= 0")

            poll = re.compile(r"/api/v1/rooms/[a-f0-9-]+$")
            page.route(poll, lambda route: route.abort())
            _wait_for_frame(guest, "#reconnecting")
            expect(connection).to_have_attribute("data-state", "offline")
            expect(guest.locator("#live-error")).to_be_hidden()
            page.unroute(poll)
            expect(connection).to_have_attribute("data-state", "online", timeout=20000)
            expect(guest.locator("#reconnecting")).to_be_hidden()

            page.reload(wait_until="domcontentloaded")
            _wait_for_frame(guest, "#lobby-screen")
            expect(guest.locator("#lobby-code")).to_have_text(code)
            expect(guest.locator("#lobby-ready")).to_have_text("Not ready")
            expect(guest.locator("#lobby-players li")).to_have_count(2)
            host_page.bring_to_front()
            expect(host.locator("#lobby-players li")).to_have_count(2, timeout=15000)
            expect(host.locator("#lobby-start")).to_be_disabled()
            page.bring_to_front()
            guest.locator("#leave-room").click()
            _wait_for_frame(guest, "#entry-screen")
            host_page.bring_to_front()
            expect(host.locator("#lobby-players li")).to_have_count(1, timeout=15000)
            host.locator("#leave-room").click()
            _wait_for_frame(host, "#entry-screen")
        finally:
            guest_ctx.close()
    finally:
        host_ctx.close()


def test_delayed_host_tab_does_not_skip_next_speaker(browser: Browser) -> None:
    contexts, pages, frames, _, _, _ = _setup_four_players(browser)
    try:
        host = pages[0]
        _ack_reveal_and_wait_for_clues(pages, frames, host)
        second = contexts[0].new_page()
        second.goto(GAME_URL, wait_until="domcontentloaded")
        other = second.frame_locator("#game-frame")
        _wait_for_frame(other, "#clues-next")
        speaker = frames[0].locator("#clues-speaker")
        initial = speaker.inner_text()
        expect(other.locator("#clues-speaker")).to_have_text(initial)

        # Both tabs act on the same turn. Deliver one request late without
        # mocking the server's response or disabling normal polling.
        commands = "**/api/v1/rooms/*/commands"
        pending = []
        second.route(commands, lambda route: pending.append(route), times=1)
        with second.expect_request(commands):
            other.locator("#clues-next").click()
        host.bring_to_front()
        with host.expect_response(commands) as first:
            frames[0].locator("#clues-next").click()
        assert first.value.ok
        expect(speaker).not_to_have_text(initial)
        next_speaker = speaker.inner_text()
        second.bring_to_front()
        with second.expect_response(commands) as stale:
            pending[0].continue_()
        assert stale.value.status == 409
        assert stale.value.json()["code"] == "E_ROOM_STALE"
        # Wait for the refresh and another poll after command processing.
        for _ in range(2):
            second.wait_for_event(
                "response",
                predicate=lambda r: (
                    r.request.method == "GET" and "/api/v1/rooms/" in r.url and r.ok
                ),
                timeout=15000,
            )
        expect(other.locator("#clues-speaker")).to_have_text(next_speaker)
    finally:
        for context in contexts:
            context.close()


def test_room_entry_recovers_from_invalid_and_unavailable_codes(browser: Browser) -> None:
    with _context(browser) as context:
        page = context.new_page()
        page.set_viewport_size({"width": 360, "height": 740})
        page.goto(GAME_URL.replace("/en/", "/ru/"), wait_until="domcontentloaded")
        frame = page.frame_locator("#game-frame")
        _wait_for_frame(frame, "#entry-screen")
        frame.locator("#create-max").select_option("4")
        frame.locator("label[for=create-mrwhite] .switch").click()
        warning = frame.locator("#create-warning")
        expect(warning).to_contain_text("минимум 5 игроков")
        frame.locator("#create-undercover").select_option("3")
        expect(warning).to_contain_text("минимум 9 игроков")
        expect(frame.locator("#create-room")).to_be_disabled()
        frame.locator("#create-max").select_option("9")
        expect(warning).to_be_hidden()
        expect(frame.locator("#create-room")).to_be_enabled()

        join = "**/api/v1/rooms/join"
        attempts = []
        page.on("request", lambda r: attempts.append(r) if r.url.endswith("/rooms/join") else None)
        code = frame.locator("#join-code")
        name = frame.locator("#join-name")
        alert = frame.locator("#join-error")
        name.fill("Майя")
        for value in ("", "ABCD", "ABCD23X", "аBCD23", "ABCDI2", "ABCDO2", "ABCD01", "ABCDß"):
            code.fill(value)
            frame.locator("#join-room").click()
            expect(alert).to_contain_text("Введите 6 символов")
            expect(code).to_be_focused()
            expect(code).to_have_attribute("aria-invalid", "true")
            expect(code).to_have_attribute("aria-describedby", "join-error")
        assert frame.locator("#entry-screen").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        assert not attempts

        for status, error, expected in [
            (404, "E_ROOM_NOT_FOUND", "Комната не найдена"),
            (410, "E_ROOM_CLOSED", "Комната закрыта"),
            (409, "E_ROOM_STARTED", "Партия уже началась"),
            (409, "E_ROOM_FULL", "В комнате нет мест"),
            (503, "E_INTERNAL", "Не удалось войти"),
        ]:
            page.route(
                join,
                lambda route, _request, status=status, error=error: route.fulfill(
                    status=status, json={"code": error, "message": "internal detail"}
                ),
                times=1,
            )
            code.fill("  aBcL29  ")
            assert code.input_value() == "  aBcL29  "
            expect(alert).to_be_hidden()
            assert code.get_attribute("aria-invalid") is None
            code.press("Enter")
            expect(alert).to_contain_text(expected)
            expect(name).to_have_value("Майя")
            expect(code).to_be_editable()
            assert attempts[-1].post_data_json == {"code": "ABCL29", "name": "Майя"}
        assert len(attempts) == 5

        with _context(browser) as host_context:
            host_page = host_context.new_page()
            host_page.goto(GAME_URL, wait_until="domcontentloaded")
            host = host_page.frame_locator("#game-frame")
            host.locator("#create-room").click()
            _wait_for_frame(host, "#lobby-screen")
            actual = host.locator("#lobby-code").inner_text()
            code.fill(f" {actual.lower()} ")
            name.press("Enter")
            _wait_for_frame(frame, "#lobby-screen")
            expect(frame.locator("#lobby-code")).to_have_text(actual)
            expect(frame.locator("#lobby-players")).to_contain_text("Майя")
            assert len(attempts) == 6
