"""Browser/E2E сценарий регистрации, входа и кабинета (§2.10).

Запуск требует живой dev-стек и явного включения:
    BA_E2E=1 BA_E2E_BASE_URL=https://portal.test:8443 \
      .venv/bin/pytest tests/e2e -m e2e

Тест создаёт уникального пользователя в dev-БД и не удаляет его
автоматически: dev-данные не являются production, а cleanup через внешний
браузерный процесс не должен маскироваться под бизнес-операцию.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pyotp
import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from tests.e2e.fixture_utils import compose_exec

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "new correct horse battery"
STAFF_PASSWORD = "staff correct horse battery"
ROOT = Path(__file__).resolve().parents[2]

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


def _identity() -> tuple[str, str, str]:
    suffix = uuid.uuid4().hex[:10]
    return f"e2e{suffix}", f"E2E{suffix}", f"e2e-{suffix}@example.test"


def _seed_hidden_result(login: str) -> tuple[str, int]:
    """Create one owner-only hidden result in the dev stack, without a PB row."""
    shell_code = (
        "import json\n"
        "from datetime import timedelta\n"
        "from django.utils import timezone\n"
        "from apps.accounts.models import User\n"
        "from apps.catalog.models import Game\n"
        "from apps.gameplay.models import GameResult, GameSession\n"
        f"login = {login!r}\n"
        "user = User.objects.get(login=login)\n"
        "game = (\n"
        "    Game.objects.filter(status='published', current_version__isnull=False)\n"
        "    .order_by('technical_id')\n"
        "    .first()\n"
        ")\n"
        "assert game is not None, 'no published game for hidden-result fixture'\n"
        "now = timezone.now()\n"
        "session = GameSession.objects.create(\n"
        "    game=game,\n"
        "    game_version=game.current_version,\n"
        "    subject_type=GameSession.SUBJECT_USER,\n"
        "    subject_id=user.id,\n"
        "    mode=GameSession.MODE_USER,\n"
        "    state=GameSession.STATE_FINISHED,\n"
        "    seed=f'hidden-e2e-{user.pk}',\n"
        "    max_session_seconds=1800,\n"
        "    activated_at=now - timedelta(seconds=30),\n"
        "    last_heartbeat_at=now,\n"
        "    finished_at=now,\n"
        ")\n"
        "result = GameResult.objects.create(\n"
        "    session=session,\n"
        "    game=game,\n"
        "    game_version=game.current_version,\n"
        "    subject_type=GameResult.SUBJECT_USER,\n"
        "    user=user,\n"
        "    epoch=game.leaderboard_epoch,\n"
        "    value=987654,\n"
        "    unit=game.score_unit,\n"
        "    duration_ms=30_000,\n"
        "    is_public=False,\n"
        "    idempotency_key=f'hidden-e2e-{user.pk}',\n"
        ")\n"
        "print(\n"
        "    'HIDDEN_FIXTURE='\n"
        "    + json.dumps({'game': game.technical_id, 'value': result.value})\n"
        ")\n"
    )
    completed = compose_exec(["python", "manage.py", "shell", "-c", shell_code], user="1000:1000")
    marker = next(
        line for line in completed.stdout.splitlines() if line.startswith("HIDDEN_FIXTURE=")
    )
    payload = json.loads(marker.split("=", 1)[1])
    return str(payload["game"]), int(payload["value"])


def _cleanup_hidden_result(login: str) -> None:
    shell_code = (
        "from apps.accounts.models import User\n"
        "from apps.gameplay.models import GameResult, GameSession\n"
        f"login = {login!r}\n"
        "user = User.objects.filter(login=login).first()\n"
        "if user is not None:\n"
        "    sessions = GameSession.objects.filter(\n"
        "        subject_id=user.id, seed=f'hidden-e2e-{user.pk}'\n"
        "    )\n"
        "    GameResult.objects.filter(session__in=sessions).delete()\n"
        "    sessions.delete()\n"
    )
    compose_exec(["python", "manage.py", "shell", "-c", shell_code], user="1000:1000")


def _register(page: Page, login: str, nickname: str, email: str) -> None:
    page.goto(f"{BASE_URL}/en/auth/register/", wait_until="domcontentloaded")
    page.locator("[name=login]").fill(login)
    page.locator("[name=nickname]").fill(nickname)
    page.locator("[name=password1]").fill(PASSWORD)
    page.locator("[name=password2]").fill(PASSWORD)
    page.locator("[name=email]").fill(email)
    page.locator("[name=age_confirmed]").check()
    page.locator("[name=terms_accepted]").check()
    page.locator("[name=privacy_accepted]").check()
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")


def _login(page: Page, login: str, password: str = PASSWORD) -> None:
    page.goto(f"{BASE_URL}/en/auth/login/", wait_until="domcontentloaded")
    page.locator("[name=username]").fill(login)
    page.locator("[name=password]").fill(password)
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")


def _ensure_staff_user(login: str, password: str) -> None:
    """Create a disposable staff account for the browser 2FA scenarios.

    The 2FA setup UI is intentionally staff-only. This is a test-only fixture in
    the live dev database; it does not touch production data or the model
    sandbox. The normal account scenarios still use browser registration.
    """
    shell_code = (
        "from apps.accounts.models import User\n"
        "from apps.accounts.services.registration import ensure_profile, register_user\n"
        f"login = {login!r}\n"
        f"password = {password!r}\n"
        "user = User.objects.filter(login=login).first()\n"
        "if user is None:\n"
        "    user = register_user(\n"
        "        login=login,\n"
        "        password=password,\n"
        "        nickname=login,\n"
        "        age_confirmed=True,\n"
        "        terms_accepted=True,\n"
        "        privacy_accepted=True,\n"
        "    )\n"
        "user.is_staff = True\n"
        "user.is_active = True\n"
        "user.set_password(password)\n"
        "user.save()\n"
        "ensure_profile(user)\n"
    )
    docker = shutil.which("docker")
    assert docker is not None, "docker is required for the staff 2FA fixture"
    subprocess.run(  # noqa: S603 - fixed local dev stack fixture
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
            shell_code,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def test_profile_shows_owner_hidden_result_and_public_api_excludes_it(page: Page) -> None:
    login, nickname, email = _identity()
    _register(page, login, nickname, email)
    try:
        game_id, value = _seed_hidden_result(login)

        page.reload(wait_until="domcontentloaded")
        row = page.locator('[data-testid="my-game-row"]').filter(
            has=page.locator('[data-testid="my-game-hidden-badge"]')
        )
        expect(row).to_have_count(1)
        expect(row.locator('[data-testid="my-game-best"]')).to_contain_text(str(value))
        expect(row.locator('[data-testid="my-game-rank"]')).to_have_text("—")
        expect(page.locator('[data-testid="my-game-hidden-badge"]')).to_be_visible()

        public_api = page.request.get(f"{BASE_URL}/api/v1/games/{game_id}/leaderboard")
        assert public_api.status == 200
        assert str(value) not in public_api.text()
    finally:
        _cleanup_hidden_result(login)


def test_registration_profile_password_and_deletion_window(page: Page) -> None:
    login, nickname, email = _identity()
    _register(page, login, nickname, email)

    assert page.locator("h1").inner_text().strip() == nickname
    assert email in page.content()
    assert "not verified" in page.content()

    export = page.request.get(f"{BASE_URL}/en/account/export/")
    assert export.status == 200
    assert export.json()["login"] == login

    page.get_by_role("banner").get_by_role("button", name="Log out").click()
    page.wait_for_url(f"{BASE_URL}/en/", wait_until="domcontentloaded")

    _login(page, login)
    page.get_by_role("link", name="Change password").click()
    page.locator("[name=old_password]").fill(PASSWORD)
    page.locator("[name=new_password1]").fill(NEW_PASSWORD)
    page.locator("[name=new_password2]").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Save password").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")

    page.get_by_role("banner").get_by_role("button", name="Log out").click()
    page.wait_for_url(f"{BASE_URL}/en/", wait_until="domcontentloaded")
    _login(page, login, NEW_PASSWORD)

    page.get_by_role("link", name="Delete account").click()
    page.locator("[name=password]").fill(NEW_PASSWORD)
    page.locator("[name=confirmation]").fill("DELETE")
    page.get_by_role("button", name="Request deletion").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")
    assert "Deletion requested" in page.content()

    page.get_by_role("button", name="Cancel deletion").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")
    assert "Deletion requested" not in page.content()


def test_registration_form_requires_consent(page: Page) -> None:
    login, nickname, email = _identity()
    page.goto(f"{BASE_URL}/en/auth/register/", wait_until="domcontentloaded")
    page.locator("[name=login]").fill(login)
    page.locator("[name=nickname]").fill(nickname)
    page.locator("[name=password1]").fill(PASSWORD)
    page.locator("[name=password2]").fill(PASSWORD)
    page.locator("[name=email]").fill(email)
    page.locator("form button[type=submit]").click()

    assert page.url.endswith("/en/auth/register/")
    assert page.locator("[name=terms_accepted]").count() == 1


def test_export_download_and_password_change(page: Page) -> None:
    login, nickname, email = _identity()
    _register(page, login, nickname, email)

    page.get_by_role("link", name="Edit profile").click()
    page.locator("[name=theme]").select_option("light")
    page.locator("[name=language_code]").select_option("ru")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_url("**/ru/account/")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.locator("[data-theme-toggle]").first.click()
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.context.clear_cookies(name="ba_theme")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.get_by_role("link", name="Изменить профиль").click()
    expect(page.get_by_role("heading", name="Изменить профиль")).to_be_visible()
    expect(page.locator("[name=theme]")).to_have_value("light")
    page.locator("[name=language_code]").select_option("en")
    page.get_by_role("button", name="Сохранить", exact=True).click()
    page.wait_for_url("**/en/account/")

    with page.expect_download() as download_info:
        page.get_by_role("link", name="Export data").click()
    download = download_info.value
    path = download.path()
    assert path is not None
    exported = json.loads(Path(path).read_text(encoding="utf-8"))
    assert exported["login"] == login
    assert exported["profile"]["theme"] == "light"
    assert exported["profile"]["language"] == "en"

    page.get_by_role("link", name="Change password").click()
    page.locator("[name=old_password]").fill(PASSWORD)
    page.locator("[name=new_password1]").fill(NEW_PASSWORD)
    page.locator("[name=new_password2]").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Save password").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")

    page.get_by_role("banner").get_by_role("button", name="Log out").click()
    page.wait_for_url(f"{BASE_URL}/en/", wait_until="domcontentloaded")
    _login(page, login, NEW_PASSWORD)
    assert page.url.endswith("/en/account/")


def test_deletion_request_sets_flag_and_cancel(page: Page) -> None:
    login, nickname, email = _identity()
    # A long unbroken local part should wrap inside the mobile profile card.
    page.set_viewport_size({"width": 320, "height": 780})
    email = "q" * 45 + login + "@example.test"
    _register(page, login, nickname, email)

    assert email in page.content()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="Delete account").click()
    page.locator("[name=password]").fill(PASSWORD)
    page.locator("[name=confirmation]").fill("DELETE")
    page.get_by_role("button", name="Request deletion").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")
    assert "Deletion requested" in page.content()

    page.get_by_role("button", name="Cancel deletion").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")
    assert "Deletion requested" not in page.content()


def test_staff_two_factor_enrollment_and_disable(page: Page) -> None:
    suffix = uuid.uuid4().hex[:10]
    login = f"e2estaff{suffix}"
    _ensure_staff_user(login, STAFF_PASSWORD)

    page.goto(f"{BASE_URL}/en/auth/login/", wait_until="domcontentloaded")
    page.locator("[name=username]").fill(login)
    page.locator("[name=password]").fill(STAFF_PASSWORD)
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/auth/2fa/setup/", wait_until="domcontentloaded")
    secret = page.locator("p:has-text('Secret:') code").inner_text()
    page.locator("[name=code]").fill(pyotp.TOTP(secret).now())
    page.get_by_role("button", name="Enable 2FA").click()
    page.get_by_text("Two-factor authentication is enabled.").wait_for(
        state="visible", timeout=10000
    )

    page.get_by_role("banner").get_by_role("button", name="Log out").click()
    page.wait_for_url(f"{BASE_URL}/en/", wait_until="domcontentloaded")

    page.goto(f"{BASE_URL}/en/auth/login/", wait_until="domcontentloaded")
    page.locator("[name=username]").fill(login)
    page.locator("[name=password]").fill(STAFF_PASSWORD)
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/auth/2fa/", wait_until="domcontentloaded")
    time.sleep(31)
    page.locator("[name=code]").fill(pyotp.TOTP(secret).now())
    page.get_by_role("button", name="Verify").click()
    page.wait_for_url("**/en/account/", wait_until="domcontentloaded")

    page.get_by_role("link", name="Disable 2FA").click()
    page.locator("[name=password]").fill(STAFF_PASSWORD)
    time.sleep(31)
    page.locator("[name=code]").fill(pyotp.TOTP(secret).now())
    page.get_by_role("button", name="Disable 2FA").click()
    page.wait_for_url("**/en/auth/login/", wait_until="domcontentloaded")

    page.goto(f"{BASE_URL}/en/auth/login/", wait_until="domcontentloaded")
    page.locator("[name=username]").fill(login)
    page.locator("[name=password]").fill(STAFF_PASSWORD)
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/auth/2fa/setup/", wait_until="domcontentloaded")
    assert "/en/auth/2fa/verify/" not in page.url


def _sandbox_link(email: str, path: str) -> str:
    """Read only a fresh test identity's matching message on the internal network."""
    code = """
import json, sys, time
from http.client import HTTPConnection
from urllib.parse import quote

def read(path):
    client = HTTPConnection("mailpit", 8025, timeout=4)
    try:
        client.request("GET", "/api/v1/" + path)
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError("Mailpit unavailable")
        return json.load(response)
    finally:
        client.close()

recipient, prefix = sys.argv[1:]
for _ in range(15):
    matches = read("search?query=" + quote("to:" + recipient))
    for message in matches["messages"]:
        if [item["Address"] for item in message["To"]] != [recipient]:
            continue
        body = read("message/" + message["ID"])["Text"]
        for word in body.split():
            if word.startswith(prefix):
                print(word)
                sys.exit(0)
    time.sleep(1)
sys.exit("Expected account link missing in Mailpit")
"""
    prefix = BASE_URL + path
    result = compose_exec(["python", "-c", code, email, prefix], timeout=45)
    link = result.stdout.strip()
    if not link.startswith(prefix):
        pytest.fail("Unexpected sandbox link origin")
    return link


def test_verify_and_recover_via_mailpit(page: Page) -> None:
    login, nickname, email = _identity()
    _register(page, login, nickname, email)
    page.goto(_sandbox_link(email, "/en/auth/verify-email/"))
    expect(page.get_by_text("verified", exact=True)).to_be_visible()
    page.get_by_role("banner").get_by_role("button", name="Log out").click()
    page.goto(f"{BASE_URL}/en/auth/login/")
    page.get_by_role("link", name="Forgot password?").click()
    page.locator("[name=email]").fill(email)
    page.get_by_role("button", name="Send link").click()
    page.wait_for_url("**/en/auth/login/")
    reset = _sandbox_link(email, "/en/auth/password-reset/confirm/")
    page.goto(reset)
    page.locator("[name=password1]").fill(NEW_PASSWORD)
    page.locator("[name=password2]").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Save password").click()
    page.wait_for_url("**/en/auth/login/")
    page.goto(reset)
    page.wait_for_url("**/en/auth/password-reset/")
    _login(page, login, NEW_PASSWORD)
    expect(page.get_by_text("verified", exact=True)).to_be_visible()
