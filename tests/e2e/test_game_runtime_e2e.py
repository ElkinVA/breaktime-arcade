"""Cross-origin runtime handshake for the App F probe game.

Requires the dev stack and a runtime probe:

    make probe-seed
    BA_E2E=1 BA_E2E_BASE_URL=https://portal.test:8443 \
      .venv/bin/pytest tests/e2e/test_game_runtime_e2e.py -m e2e
"""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Iterator
from urllib.parse import quote, urlsplit

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from tests.e2e.fixture_utils import compose_exec

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
_PARSED_BASE = urlsplit(BASE_URL)
PORTAL_ORIGIN = f"{_PARSED_BASE.scheme}://{_PARSED_BASE.netloc}"
GAME_ORIGIN = (
    f"https://probe.games.test:{_PARSED_BASE.port}"
    if _PARSED_BASE.port
    else "https://probe.games.test"
)

pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip(
        "BA_E2E не включён; задайте BA_E2E=1 и BA_E2E_BASE_URL",
        allow_module_level=True,
    )


@pytest.fixture(scope="module", autouse=True)
def probe_runtime() -> Iterator[None]:
    """Seed the test-only probe before the module and archive it afterwards.

    The fixture owns the whole lifecycle so a failed test cannot leave a
    published probe game in the dev catalog. Cleanup is idempotent and only
    targets the fixed ``probe`` technical id.
    """
    try:
        compose_exec(["python", "manage.py", "probe_seed"])
        compose_exec(
            ["python", "scripts/publish_probe.py"],
            user="10001:10001",
            env=("BA_RUNTIME_ROOT=/app/runtime",),
        )
        yield
    finally:
        compose_exec(
            ["python", "tests/e2e/probe_fixture.py", "cleanup"],
            user="10001:10001",
        )


@pytest.fixture(scope="module")
def browser() -> Browser:
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            headless=True,
            args=["--host-resolver-rules=MAP probe.games.test 127.0.0.1"],
        )
        yield instance
        instance.close()


@pytest.fixture
def page(browser: Browser) -> Page:
    context = browser.new_context(
        ignore_https_errors=True,
        viewport={"width": 1280, "height": 720},
    )
    instance = context.new_page()
    yield instance
    context.close()


def test_probe_handshake_and_storage_relay(page: Page) -> None:
    response = page.goto(f"{BASE_URL}/en/games/probe/play/", wait_until="domcontentloaded")
    assert response is not None
    assert response.status == 200

    frame = page.frame_locator("#game-frame")
    status = frame.locator("#probe-status")
    expect(status).to_have_attribute("data-state", "ready", timeout=15000)
    expect(frame.locator("#probe-context")).to_contain_text('"gameId": "probe"')
    assert page.frames[1].url.startswith(f"{GAME_ORIGIN}/v/")

    frame.locator("#probe-storage").click()
    expect(status).to_have_attribute("data-state", "storage", timeout=10000)
    expect(status).to_contain_text('"n":1')

    frame.locator("#probe-bad").click()
    expect(status).to_have_attribute("data-state", "host-error", timeout=10000)
    expect(status).to_contain_text("E_MESSAGE_INVALID")


def test_probe_guest_submit_is_forbidden_and_leaderboard_survives(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/probe/play/", wait_until="domcontentloaded")

    frame = page.frame_locator("#game-frame")
    status = frame.locator("#probe-status")
    expect(status).to_have_attribute("data-state", "ready", timeout=15000)

    frame.locator("#probe-submit").click()
    expect(status).to_have_attribute("data-state", "submitted", timeout=10000)
    expect(status).to_contain_text("E_GUEST_FORBIDDEN")

    frame.locator("#probe-leaderboard").click()
    expect(status).to_have_attribute("data-state", "leaderboard", timeout=10000)
    expect(status).to_contain_text('"entries"')


def test_probe_restart_opens_a_new_session(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/probe/play/", wait_until="domcontentloaded")

    frame = page.frame_locator("#game-frame")
    status = frame.locator("#probe-status")
    expect(status).to_have_attribute("data-state", "ready", timeout=15000)
    old_context = frame.locator("#probe-context").inner_text()

    frame.locator("#probe-restart").click()
    expect(status).to_have_attribute("data-state", "restarted", timeout=15000)
    new_session = json.loads(status.inner_text())["sessionId"]
    assert f'"sessionId": "{new_session}"' not in old_context


def test_probe_exit_keeps_the_portal_usable(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/probe/play/", wait_until="domcontentloaded")

    frame = page.frame_locator("#game-frame")
    status = frame.locator("#probe-status")
    expect(status).to_have_attribute("data-state", "ready", timeout=15000)

    with page.expect_response("**/api/v1/sessions/*/close") as closed:
        frame.locator("#probe-exit").click()
    assert closed.value.status == 204
    expect(page).to_have_url(f"{BASE_URL}/en/games/probe/")
    expect(page.get_by_test_id("detail-play")).to_be_visible()


def test_authenticated_player_submits_leaderboard_and_returns(page: Page) -> None:
    suffix = uuid.uuid4().hex[:10]
    login = f"probe{suffix}"
    nickname = f"ProbeGuest{suffix}"
    detail = f"{BASE_URL}/en/games/probe/"
    page.goto(detail, wait_until="domcontentloaded")
    page.locator('header a[href*="/auth/register/"]').click()
    page.locator("[name=login]").fill(login)
    page.locator("[name=nickname]").fill(nickname)
    page.locator("[name=password1]").fill("correct horse battery staple")
    page.locator("[name=password2]").fill("correct horse battery staple")
    page.locator("[name=age_confirmed]").check()
    page.locator("[name=terms_accepted]").check()
    page.locator("[name=privacy_accepted]").check()
    page.locator("form button[type=submit]").click()
    page.wait_for_url(detail, wait_until="domcontentloaded")

    page.goto(f"{BASE_URL}/en/games/probe/play/", wait_until="domcontentloaded")
    frame = page.frame_locator("#game-frame")
    status = frame.locator("#probe-status")
    expect(status).to_have_attribute("data-state", "ready", timeout=15000)

    # Probe declares durationMs = minPlaytimeSeconds * 1000 (15 s) and the
    # server allows a 5 s tolerance, so credited time must be >= 10 s. Keep a
    # 3 s margin: the WSL host clock can step backward (R-063), so an 11 s
    # wait is too close to the 10 s boundary under load.
    page.wait_for_timeout(13000)
    frame.locator("#probe-submit").click()
    expect(status).to_have_attribute("data-state", "submitted", timeout=15000)
    expect(status).to_contain_text('"status":"saved"')
    expect(status).to_contain_text('"isPersonalBest":true')

    frame.locator("#probe-leaderboard").click()
    expect(status).to_have_attribute("data-state", "leaderboard", timeout=10000)
    payload = json.loads(status.inner_text())
    # The leaderboard response is capped to the top entries; on a long-lived
    # dev database a fresh personal best can be ranked below that cap. Assert
    # the observable rank instead of assuming the new nickname is in the top.
    assert isinstance(payload["myRank"], int)
    assert payload["myRank"] >= 1
    assert any(entry["nickname"] == nickname for entry in payload["entries"]) or payload[
        "myRank"
    ] > len(payload["entries"])

    page.locator("a[href$='/games/probe/']").first.click()
    page.wait_for_url("**/en/games/probe/", wait_until="domcontentloaded")

    page.set_viewport_size({"width": 320, "height": 660})
    board = detail + "leaderboard/"
    page.goto(board)
    expect(page.get_by_test_id("personal-rank")).to_have_text(str(payload["myRank"]))
    best = page.get_by_test_id("personal-best-value").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth") <= 320
    page.locator('header a[href$="/account/"]').click()
    expect(page.get_by_test_id("my-game-best")).to_have_text(best)
    assert page.evaluate("document.documentElement.scrollWidth") <= 320
    page.locator('header form[action$="/logout/"] button').click()
    page.wait_for_url(f"{BASE_URL}/en/")
    page.goto(board)
    expect(page.get_by_test_id("personal-section")).to_have_count(0)
    page.locator('header a[href*="/auth/login/"]').click()
    page.locator("[name=username]").fill(login)
    page.locator("[name=password]").fill("correct horse battery staple")
    page.locator("main form button[type=submit]").click()
    page.wait_for_url(board)
    expect(page.get_by_test_id("personal-best-value")).to_have_text(best)
    expect(page.get_by_test_id("personal-rank")).to_have_text(str(payload["myRank"]))


def test_probe_rejects_mismatched_portal_origin(page: Page) -> None:
    page.goto(f"{BASE_URL}/en/games/probe/play/", wait_until="domcontentloaded")
    frame_locator = page.locator("#game-frame")
    # Session creation is asynchronous now; wait for the player to set src.
    expect(frame_locator).to_have_attribute(
        "src", re.compile(r"^https://probe\.games\.test"), timeout=15000
    )
    runtime_url = frame_locator.get_attribute("src")
    assert runtime_url is not None
    bad_url = runtime_url.replace(
        f"p={quote(PORTAL_ORIGIN, safe='')}",
        f"p={quote('https://evil.test', safe='')}",
    )
    page.evaluate(
        """(src) => {
            const frame = document.createElement("iframe");
            frame.id = "bad-frame";
            frame.src = src;
            document.body.appendChild(frame);
        }""",
        bad_url,
    )
    bad_status = page.frame_locator("#bad-frame").locator("#probe-status")
    expect(bad_status).to_have_attribute("data-state", "error", timeout=15000)
    expect(bad_status).to_contain_text("BA_SDK_BAD_FRAGMENT")
