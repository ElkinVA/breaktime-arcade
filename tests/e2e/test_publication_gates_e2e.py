"""Browser acceptance for the mandatory publication gates (§2.14.2, §2.14.5).

Covers the real CRM flow in a live dev stack:

* first-version manual review, step-up and publication;
* an epoch decision when the score rules change, plus cancellation;
* a stale publish form after another staff publication;
* the readiness wording that separates automatic checks from the pending
  owner decision.

Run with the dev stack up::

    BA_E2E=1 BA_E2E_BASE_URL=https://portal.test:8443 \
      .venv/bin/pytest tests/e2e/test_publication_gates_e2e.py -m e2e
"""

from __future__ import annotations

import json
import os
import time
import uuid

import pyotp
import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from tests.e2e.fixture_utils import compose_exec

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
PASSWORD = "publish gate correct horse battery"
TOTP_INTERVAL_SECONDS = 30
SEED_MARKER = "PUBLISH_E2E_SEED="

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


def _totp_value(secret: str, *, after: int | None = None) -> tuple[str, int]:
    deadline = time.monotonic() + TOTP_INTERVAL_SECONDS + 5
    while True:
        now_counter = int(time.time()) // TOTP_INTERVAL_SECONDS
        if after is None:
            counter = now_counter
        else:
            candidates = [
                candidate
                for candidate in (now_counter - 1, now_counter, now_counter + 1)
                if candidate > after
            ]
            if not candidates:
                if time.monotonic() >= deadline:
                    raise AssertionError("Could not obtain a fresh TOTP window")
                time.sleep(1)
                continue
            counter = min(candidates)
        return pyotp.TOTP(secret).at(counter * TOTP_INTERVAL_SECONDS), counter


def _login_with_2fa(page: Page, seed: dict[str, str]) -> int:
    page.goto(f"{BASE_URL}/en/auth/login/?next=/crm/", wait_until="domcontentloaded")
    page.locator("[name=username]").fill(seed["login"])
    page.locator("[name=password]").fill(seed["password"])
    page.locator("form button[type=submit]").click()
    page.wait_for_url("**/en/auth/2fa/", wait_until="domcontentloaded")
    code, counter = _totp_value(seed["secret"])
    page.locator("[name=code]").fill(code)
    page.get_by_role("button", name="Verify").click()
    page.wait_for_url("**/crm/", wait_until="domcontentloaded")
    return counter


def _seed(scenario: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    login = f"e2egate{suffix}"
    secret = pyotp.random_base32()
    technical_id = f"e2egate{suffix}"
    game_id = str(uuid.uuid4())
    current_id = str(uuid.uuid4())
    candidate_id = str(uuid.uuid4())
    alternative_id = str(uuid.uuid4())
    draft_id = str(uuid.uuid4())

    def version_block(version_id: str, semver: str, direction: str, schema: int) -> list[str]:
        return [
            "version = GameVersion.objects.create(",
            f"    id={version_id!r},",
            "    game=game,",
            f"    semver={semver!r},",
            f"    package_hash={version_id.replace('-', '') + version_id.replace('-', '')!r},",
            f"    runtime_hash={version_id.replace('-', '') + version_id.replace('-', '')!r},",
            "    sdk_version='1.1.0',",
            "    size_bytes=1000,",
            "    manifest={'score': {",
            f"        'direction': {direction!r},",
            f"        'schemaVersion': {schema},",
            "    }},",
            "    supported_languages=['en'],",
            "    validation_report={'ok': True, 'summary': {'blocker': 0}},",
            "    e2e_report={'passed': True, 'playwright': True},",
            ")",
            "from apps.catalog.models import GameVersionCatalog",
            "from apps.pipeline.services.snapshot import GAME_METADATA_FIELDS, _save_catalog_hash",
            "catalog = GameVersionCatalog.objects.create(",
            "    version=version,",
            "    primary_genre=game.primary_genre,",
            "    **{field: getattr(game, field) for field in GAME_METADATA_FIELDS",
            "       if field != 'primary_genre'},",
            ")",
            "_save_catalog_hash(catalog)",
        ]

    lines = [
        "import json",
        "import uuid",
        "from django.utils import timezone",
        "from apps.accounts.models import StaffRole, User",
        "from apps.catalog.models import Game, GameVersion, Genre",
        "from apps.pipeline.models import GameImportDraft",
        f"login = {login!r}",
        f"password = {PASSWORD!r}",
        f"secret = {secret!r}",
        f"technical_id = {technical_id!r}",
        f"game_id = {game_id!r}",
        f"current_id = {current_id!r}",
        f"candidate_id = {candidate_id!r}",
        f"alternative_id = {alternative_id!r}",
        f"draft_id = {draft_id!r}",
        f"scenario = {scenario!r}",
        "user = User.objects.create_user(",
        "    login=login,",
        "    password=password,",
        "    is_staff=True,",
        "    crm_role=StaffRole.OWNER,",
        ")",
        "user.totp_secret = secret",
        "user.totp_confirmed_at = timezone.now()",
        "user.totp_last_counter = None",
        "user.save(update_fields=['totp_secret', 'totp_confirmed_at', 'totp_last_counter'])",
        "genre, _ = Genre.objects.get_or_create(code='e2egate')",
        "game = Game.objects.create(",
        "    id=game_id,",
        "    technical_id=technical_id,",
        "    host_label=technical_id,",
        "    slug=f'e2e-gate-{technical_id}',",
        "    primary_genre=genre,",
        "    status=Game.STATUS_DRAFT,",
        ")",
        "current = None",
        "candidate = None",
        "alternative = None",
        "if scenario == 'first_review':",
        *[f"    {line}" for line in version_block(candidate_id, "1.0.0", "higher_is_better", 1)],
        "    candidate = version",
        "elif scenario in {'epoch', 'stale'}:",
        "    game.status = Game.STATUS_PUBLISHED",
        "    game.published_at = timezone.now()",
        "    game.save(update_fields=['status', 'published_at'])",
        *[f"    {line}" for line in version_block(current_id, "1.0.0", "higher_is_better", 1)],
        "    current = version",
        "    game.current_version = current",
        "    game.score_direction = 'higher_is_better'",
        "    game.score_schema_version = 1",
        "    game.save(update_fields=['current_version'])",
        "    game.save(update_fields=['score_direction', 'score_schema_version'])",
        *[f"    {line}" for line in version_block(candidate_id, "2.0.0", "higher_is_better", 2)],
        "    candidate = version",
        "    if scenario == 'stale':",
        *[
            f"        {line}"
            for line in version_block(alternative_id, "3.0.0", "lower_is_better", 1)
        ],
        "        alternative = version",
        "draft = GameImportDraft.objects.create(",
        "    id=draft_id,",
        f"    package_hash={suffix + 'a' * 56!r},",
        "    status=GameImportDraft.STATUS_IMPORTED,",
        "    game=game,",
        "    version=candidate,",
        ")",
        "print('PUBLISH_E2E_SEED=' + json.dumps({",
        "    'login': login,",
        "    'password': password,",
        "    'secret': secret,",
        "    'user_id': str(user.pk),",
        "    'game_id': str(game.pk),",
        "    'current_version_id': str(current.pk) if current else '',",
        "    'candidate_version_id': str(candidate.pk),",
        "    'alternative_version_id': str(alternative.pk) if alternative else '',",
        "    'draft_id': str(draft.pk),",
        "    'technical_id': technical_id,",
        "    'semver': candidate.semver,",
        "}))",
    ]
    completed = compose_exec(
        ["python", "manage.py", "shell", "-c", "\n".join(lines)],
        user="1000:1000",
        timeout=180,
    )
    for line in completed.stdout.splitlines():
        if line.startswith(SEED_MARKER):
            payload = json.loads(line[len(SEED_MARKER) :])
            return {str(key): str(value) for key, value in payload.items()}
    raise AssertionError(
        f"publication E2E fixture did not return identifiers: {completed.stdout}\n"
        f"{completed.stderr}"
    )


def _cleanup(seed: dict[str, str]) -> None:
    version_ids = [
        seed["current_version_id"],
        seed["candidate_version_id"],
        seed["alternative_version_id"],
    ]
    lines = [
        "from apps.accounts.models import User",
        "from apps.catalog.models import Game, GameVersion",
        "from apps.pipeline.models import GameImportDraft",
        f"draft_id = {seed['draft_id']!r}",
        f"game_id = {seed['game_id']!r}",
        f"user_id = {seed['user_id']!r}",
        f"version_ids = {[item for item in version_ids if item]!r}",
        "GameImportDraft.objects.filter(pk=draft_id).delete()",
        "game = Game.objects.filter(pk=game_id).first()",
        "if game is not None:",
        "    game.current_version = None",
        "    game.save(update_fields=['current_version'])",
        "GameVersion.objects.filter(pk__in=version_ids).delete()",
        "if game is not None:",
        "    game.status = Game.STATUS_ARCHIVED",
        "    game.save(update_fields=['status'])",
        "User.objects.filter(pk=user_id).delete()",
        "print('PUBLISH_E2E_CLEANUP=ok')",
    ]
    completed = compose_exec(
        ["python", "manage.py", "shell", "-c", "\n".join(lines)],
        user="1000:1000",
        timeout=180,
    )
    if "PUBLISH_E2E_CLEANUP=ok" not in completed.stdout:
        raise AssertionError(f"publication E2E cleanup did not confirm: {completed.stdout}")


@pytest.fixture
def seeded_publication() -> dict[str, str]:
    seed = _seed("first_review")
    try:
        yield seed
    finally:
        _cleanup(seed)


@pytest.fixture
def seeded_epoch() -> dict[str, str]:
    seed = _seed("epoch")
    try:
        yield seed
    finally:
        _cleanup(seed)


@pytest.fixture
def seeded_stale() -> dict[str, str]:
    seed = _seed("stale")
    try:
        yield seed
    finally:
        _cleanup(seed)


def _game_state(game_id: str) -> dict[str, str]:
    completed = compose_exec(
        [
            "python",
            "manage.py",
            "shell",
            "-c",
            (
                "from apps.catalog.models import Game\n"
                f"game = Game.objects.get(pk={game_id!r})\n"
                "print('GAME_STATE=' + str(game.leaderboard_epoch) + ':' + "
                "str(game.current_version_id))\n"
            ),
        ],
        user="1000:1000",
        timeout=120,
    )
    for line in completed.stdout.splitlines():
        if line.startswith("GAME_STATE="):
            epoch, current = line.split("=", 1)[1].split(":", 1)
            return {"epoch": epoch, "current_version_id": current}
    raise AssertionError(f"could not read game state: {completed.stdout}\n{completed.stderr}")


def test_first_version_manual_review_then_publish(
    page: Page, seeded_publication: dict[str, str]
) -> None:
    login_counter = _login_with_2fa(page, seeded_publication)
    draft = seeded_publication["draft_id"]

    page.goto(f"{BASE_URL}/crm/wizard/{draft}/check/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-wizard-manual-review-form"]')).to_be_visible()
    expect(page.locator('[data-testid="crm-wizard-not-ready"]')).to_contain_text(
        "обязательную ручную проверку"
    )

    code, review_counter = _totp_value(seeded_publication["secret"], after=login_counter)
    for key in ("visual", "controls", "security", "localization", "score"):
        page.locator(f'[name="{key}"]').check()
    page.locator('[data-testid="crm-wizard-manual-review-form"] [name="password"]').fill(
        seeded_publication["password"]
    )
    page.locator('[data-testid="crm-wizard-manual-review-form"] [name="totp_code"]').fill(code)
    page.locator('[data-testid="crm-wizard-manual-review-submit"]').click()
    page.wait_for_url(f"**/crm/wizard/{draft}/check/", wait_until="domcontentloaded")

    expect(page.locator('[data-testid="crm-wizard-manual-review-complete"]')).to_contain_text(
        seeded_publication["login"]
    )
    expect(page.locator('[data-testid="crm-wizard-next-publish"]')).to_be_visible()

    page.locator('[data-testid="crm-wizard-next-publish"]').click()
    page.wait_for_url(f"**/crm/wizard/{draft}/publish/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-wizard-publish-form"]')).to_be_visible()
    expect(page.locator('[name="expected_target_version_id"]')).to_have_value(
        seeded_publication["candidate_version_id"]
    )
    publish_code, _counter = _totp_value(seeded_publication["secret"], after=review_counter)
    page.locator('[name="password"]').fill(seeded_publication["password"])
    page.locator('[name="totp_code"]').fill(publish_code)
    page.locator('[data-testid="crm-wizard-publish-submit"]').click()
    page.wait_for_url(
        f"**/crm/games/{seeded_publication['game_id']}/", wait_until="domcontentloaded"
    )

    expect(page.locator('[data-testid="crm-message"]')).to_contain_text("опубликована")
    expect(page.locator('[data-testid="crm-card-current-version"]')).to_contain_text(
        seeded_publication["semver"]
    )
    state = _game_state(seeded_publication["game_id"])
    assert state["current_version_id"] == seeded_publication["candidate_version_id"]


def test_epoch_decision_new_epoch_publishes(page: Page, seeded_epoch: dict[str, str]) -> None:
    login_counter = _login_with_2fa(page, seeded_epoch)
    draft = seeded_epoch["draft_id"]

    page.goto(f"{BASE_URL}/crm/wizard/{draft}/check/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-wizard-ready"]')).to_contain_text(
        "Автоматические проверки пройдены."
    )
    expect(page.locator('[data-testid="crm-wizard-epoch-required"]')).to_contain_text(
        "требуется решение владельца об эпохе рекордов"
    )
    page.locator('[data-testid="crm-wizard-next-publish"]').click()
    page.wait_for_url(f"**/crm/wizard/{draft}/publish/", wait_until="domcontentloaded")

    selector = page.locator('[data-testid="crm-wizard-epoch-decision"] select')
    expect(selector).to_be_visible()
    options = selector.locator("option").evaluate_all(
        "options => options.map(option => option.value)"
    )
    assert options == ["", "new_epoch", "cancel"]
    assert selector.get_attribute("required") is not None
    expect(page.locator('[data-testid="crm-wizard-publish-ready"]')).to_contain_text(
        "решение об эпохе рекордов ещё требуется"
    )

    selector.select_option("new_epoch")
    code, _counter = _totp_value(seeded_epoch["secret"], after=login_counter)
    page.locator('[name="password"]').fill(seeded_epoch["password"])
    page.locator('[name="totp_code"]').fill(code)
    page.locator('[data-testid="crm-wizard-publish-submit"]').click()
    page.wait_for_url(f"**/crm/games/{seeded_epoch['game_id']}/", wait_until="domcontentloaded")

    expect(page.locator('[data-testid="crm-message"]')).to_contain_text("опубликована")
    state = _game_state(seeded_epoch["game_id"])
    assert state["current_version_id"] == seeded_epoch["candidate_version_id"]
    assert state["epoch"] == "2"


def test_epoch_decision_cancel_changes_nothing(page: Page, seeded_epoch: dict[str, str]) -> None:
    login_counter = _login_with_2fa(page, seeded_epoch)
    draft = seeded_epoch["draft_id"]
    before = _game_state(seeded_epoch["game_id"])

    page.goto(f"{BASE_URL}/crm/wizard/{draft}/publish/", wait_until="domcontentloaded")
    page.locator('[data-testid="crm-wizard-epoch-decision"] select').select_option("cancel")
    code, _counter = _totp_value(seeded_epoch["secret"], after=login_counter)
    page.locator('[name="password"]').fill(seeded_epoch["password"])
    page.locator('[name="totp_code"]').fill(code)
    page.locator('[data-testid="crm-wizard-publish-submit"]').click()

    expect(page.locator('[data-testid="crm-wizard-publish-error"]')).to_contain_text(
        "Публикация отменена"
    )
    state = _game_state(seeded_epoch["game_id"])
    assert state == before


def test_stale_publish_form_is_rejected_then_refreshed_form_works(
    page: Page, seeded_stale: dict[str, str]
) -> None:
    login_counter = _login_with_2fa(page, seeded_stale)
    draft = seeded_stale["draft_id"]

    page.goto(f"{BASE_URL}/crm/wizard/{draft}/publish/", wait_until="domcontentloaded")
    expected_before = page.locator('[name="expected_current_version_id"]').input_value()
    assert expected_before == seeded_stale["current_version_id"]

    # Another staff publication happens after the owner opened the form.
    compose_exec(
        [
            "python",
            "manage.py",
            "shell",
            "-c",
            (
                "from apps.catalog.models import Game, GameVersion\n"
                "from apps.pipeline.services.publishing import publish_version\n"
                f"game = Game.objects.get(pk={seeded_stale['game_id']!r})\n"
                f"candidate = GameVersion.objects.get("
                f"pk={seeded_stale['alternative_version_id']!r})\n"
                "result = publish_version(game, candidate, epoch_decision='new_epoch')\n"
                "print('INTERNAL_PUBLISH=' + str(result.ok) + ':' + result.reason)\n"
            ),
        ],
        user="1000:1000",
        timeout=120,
    )
    after_internal = _game_state(seeded_stale["game_id"])
    assert after_internal["current_version_id"] == seeded_stale["alternative_version_id"]
    assert after_internal["epoch"] == "2"

    page.locator('[data-testid="crm-wizard-epoch-decision"] select').select_option("new_epoch")
    code, stale_counter = _totp_value(seeded_stale["secret"], after=login_counter)
    page.locator('[name="password"]').fill(seeded_stale["password"])
    page.locator('[name="totp_code"]').fill(code)
    page.locator('[data-testid="crm-wizard-publish-submit"]').click()

    expect(page.locator('[data-testid="crm-wizard-publish-error"]')).to_contain_text(
        "Состояние игры изменилось"
    )
    assert _game_state(seeded_stale["game_id"]) == after_internal
    expect(page.locator('[name="expected_current_version_id"]')).to_have_value(
        seeded_stale["alternative_version_id"]
    )

    # The re-rendered form carries the fresh expected state.
    page.locator('[data-testid="crm-wizard-epoch-decision"] select').select_option("new_epoch")
    fresh_code, _counter = _totp_value(seeded_stale["secret"], after=stale_counter)
    page.locator('[name="password"]').fill(seeded_stale["password"])
    page.locator('[name="totp_code"]').fill(fresh_code)
    page.locator('[data-testid="crm-wizard-publish-submit"]').click()
    page.wait_for_url(f"**/crm/games/{seeded_stale['game_id']}/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-message"]')).to_contain_text("опубликована")
    state = _game_state(seeded_stale["game_id"])
    assert state["current_version_id"] == seeded_stale["candidate_version_id"]
    assert state["epoch"] == "3"
