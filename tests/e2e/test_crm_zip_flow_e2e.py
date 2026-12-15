"""Real-browser CRM ZIP upload → isolated zip-worker → publish → rollback.

This is a product-flow E2E, not a pre-seeded card test. It creates a
disposable owner and uploads two unique ZIP packages through the actual CRM
wizard file input; the web request must wait for the isolated ``zip-worker``
queue result. The remaining publication/manual-review/step-up/rollback
decisions are made through the real CRM HTML pages, and the public result is
checked in a separate anonymous browser context.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import time
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pyotp
import pytest
from PIL import Image
from playwright.sync_api import Browser, Page, expect, sync_playwright
from tests.e2e.fixture_utils import compose_args, compose_exec

BASE_URL = os.environ.get("BA_E2E_BASE_URL", "https://portal.test:8443").rstrip("/")
PASSWORD = "zip flow correct horse battery"
ROOT = Path(__file__).resolve().parents[2]
SUFFIX = uuid.uuid4().hex[:8]
TECHNICAL_ID = f"e2ezip{SUFFIX}"
SLUG = TECHNICAL_ID
GAME_NAME = f"E2E ZIP Flow {SUFFIX}"
TOTP_INTERVAL_SECONDS = 30
SEED_MARKER = "ZIP_FLOW_E2E_SEED="
STATE_MARKER = "ZIP_FLOW_E2E_STATE="
CLEANUP_MARKER = "ZIP_FLOW_E2E_CLEANUP="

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
            args=[
                "--host-resolver-rules="
                "MAP portal.test 127.0.0.1, MAP *.games.test 127.0.0.1, "
                f"MAP {TECHNICAL_ID}.games.test 127.0.0.1"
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
    instance.set_default_timeout(120_000)
    instance.set_default_navigation_timeout(120_000)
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


def _seed_staff() -> dict[str, str]:
    secret = pyotp.random_base32()
    login = f"e2ezipstaff{SUFFIX}"
    lines = [
        "import json",
        "from django.utils import timezone",
        "from apps.accounts.models import StaffRole, User",
        "from apps.catalog.models import Genre",
        f"login = {login!r}",
        f"password = {PASSWORD!r}",
        f"secret = {secret!r}",
        "Genre.objects.get_or_create(code='casual', defaults={'sort_order': 10})",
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
        f"print({SEED_MARKER!r} + json.dumps({{'login': login, 'password': password, "
        "'secret': secret, 'user_id': str(user.pk)}))",
    ]
    completed = compose_exec(
        ["python", "manage.py", "shell", "-c", "\n".join(lines)],
        user="10001:10001",
        timeout=180,
    )
    for line in completed.stdout.splitlines():
        if line.startswith(SEED_MARKER):
            return {str(k): str(v) for k, v in json.loads(line[len(SEED_MARKER) :]).items()}
    safe_stdout = completed.stdout.replace(secret, "[REDACTED]").replace(PASSWORD, "[REDACTED]")
    with contextlib.suppress(Exception):
        _cleanup({"login": login})
    raise AssertionError(
        f"ZIP flow staff seed failed (exit {completed.returncode}):\n"
        f"stdout: {safe_stdout[-2000:]}\nstderr: {completed.stderr[-2000:]}"
    )


def _png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1280, 720), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _catalog() -> dict[str, object]:
    return {
        "name": GAME_NAME,
        "shortDescription": f"Unique browser ZIP flow {SUFFIX}",
        "description": "D" * 300,
        "instructions": "Use the arrow keys",
        "controls": "Arrow keys",
        "seoTitle": GAME_NAME,
        "seoDescription": "Browser flow SEO description",
        "coverAlt": "Browser flow cover",
        "screenshotAlts": ["Browser flow one", "Browser flow two"],
    }


def _manifest(version: str) -> dict[str, object]:
    return {
        "cartridge": 1,
        "protocol": 1,
        "id": TECHNICAL_ID,
        "version": version,
        "sdkVersion": "^1.0",
        "name": GAME_NAME,
        "entry": "index.html",
        "genre": "casual",
        "tags": [],
        "supportedLanguages": ["en"],
        "defaultLanguage": "en",
        "mobileSupport": True,
        "orientation": "any",
        "estimatedPlayMinutes": 5,
        "theme": {"accent": "#39FF88"},
        "score": {
            "type": "integer",
            "unit": "points",
            "direction": "higher_is_better",
            "minValue": 0,
            "maxValue": 1000,
            "schemaVersion": 1,
        },
        "limits": {
            "minPlaytimeSeconds": 15,
            "maxSessionSeconds": 1800,
            "pauseOnBlur": True,
        },
        "capabilities": {
            "wasm": False,
            "pointerLock": False,
            "storage": "sdk",
            "externalOrigins": [],
        },
        "leaderboard": {"enabled": True, "claimedVerification": "client_reported"},
        "assets": {
            "cover": "assets/cover.png",
            "screenshots": ["assets/screen-1.png", "assets/screen-2.png"],
            "critical": [
                "index.html",
                "css/style.css",
                "js/ba-sdk.js",
                "js/rng.js",
                "js/game.js",
                "locales/en.json",
            ],
            "criticalPathBytes": 20000,
        },
        "credits": [{"author": "E2E", "license": "CC0-1.0", "aiGenerated": True}],
    }


def _package(version: str, marker: str, path: Path) -> Path:
    files: dict[str, bytes] = {
        "manifest.json": json.dumps(_manifest(version)).encode(),
        "index.html": (
            f'<!doctype html><html lang="en" data-runtime-marker="{marker}">'
            '<head><link rel="stylesheet" href="css/style.css"></head>'
            '<body><main id="app">E2E ZIP runtime '
            f'{marker}</main><script src="js/ba-sdk.js"></script>'
            '<script src="js/rng.js"></script>'
            '<script src="js/game.js"></script></body></html>'
        ).encode(),
        "css/style.css": b"body { margin: 0; font-family: sans-serif; }",
        "js/ba-sdk.js": b"/* BA-SDK MOCK - replaced by the platform */",
        "js/rng.js": b"var seeded = 1;",
        "js/game.js": (
            "(async () => {\n"
            "  try {\n"
            "    const ba = await BreaktimeArcade.init({ timeoutMs: 5000 });\n"
            "    ba.ready();\n"
            f"    window.__zipFlowMarker = {marker!r};\n"
            "  } catch (error) {\n"
            "    console.error(error);\n"
            "  }\n"
            "})();\n"
        ).encode(),
        "locales/en.json": json.dumps({"start": "START"}).encode(),
        "catalog/en.json": json.dumps(_catalog()).encode(),
        "assets/cover.png": _png((10, 20, 30)),
        "assets/screen-1.png": _png((40, 50, 60)),
        "assets/screen-2.png": _png((70, 80, 90)),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in files.items():
            archive.writestr(name, payload)
    return path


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


def _step_up(page: Page, seed: dict[str, str], next_path: str, after: int) -> int:
    page.goto(
        f"{BASE_URL}/crm/step-up/?next={quote(next_path, safe='')}",
        wait_until="domcontentloaded",
    )
    code, counter = _totp_value(seed["secret"], after=after)
    page.locator('[data-testid="crm-step-up-password"]').fill(seed["password"])
    page.locator('[data-testid="crm-step-up-totp"]').fill(code)
    with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
        page.locator('[data-testid="crm-step-up-submit"]').click()
    page.wait_for_url(f"**{next_path}", wait_until="domcontentloaded")
    return counter


def _upload_zip(page: Page, zip_path: Path, *, game_id: str = "") -> str:
    suffix = f"?game_id={game_id}" if game_id else ""
    page.goto(f"{BASE_URL}/crm/wizard/upload/{suffix}", wait_until="domcontentloaded")
    page.locator('[data-testid="crm-wizard-upload-input"]').set_input_files(str(zip_path))
    with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
        page.locator('[data-testid="crm-wizard-upload-submit"]').click()
    page.wait_for_url("**/crm/wizard/*/analysis/", wait_until="domcontentloaded")
    match = re.search(r"/crm/wizard/([0-9a-f-]{36})/analysis/", page.url)
    assert match is not None, page.url
    return match.group(1)


def _state(draft_id: str) -> dict[str, str]:
    code = (
        "import json\n"
        "from apps.catalog.models import Game\n"
        "from apps.pipeline.models import GameImportDraft, GameVersionCandidate, ZipExtractionJob\n"
        f"draft = GameImportDraft.objects.get(pk={draft_id!r})\n"
        "job = ZipExtractionJob.objects.filter(draft=draft).order_by('-created_at').first()\n"
        "candidate = GameVersionCandidate.objects.filter(draft=draft).first()\n"
        "game = draft.game\n"
        f"print({STATE_MARKER!r} + json.dumps({{"
        "'draft_id': str(draft.id), 'draft_status': draft.status, "
        "'job_id': str(job.id) if job else '', "
        "'job_status': job.status if job else '', "
        "'job_queue': job.queue if job else '', "
        "'job_task_id': job.task_id if job else '', "
        "'job_source': job.source_path if job else '', "
        "'job_result': job.result_path if job else '', "
        "'game_id': str(game.id) if game else '', "
        "'game_status': game.status if game else '', "
        "'current_version_id': str(game.current_version_id) "
        "if game and game.current_version_id else '', "
        "'version_id': str(draft.version_id) if draft.version_id else '', "
        "'semver': draft.version.semver if draft.version else '', "
        "'version_runtime_hash': draft.version.runtime_hash if draft.version else '', "
        "'current_runtime_hash': game.current_version.runtime_hash "
        "if game and game.current_version else '', "
        "'candidate_status': candidate.status if candidate else '', "
        "'e2e_playwright': bool((draft.e2e_report or {}).get('playwright')), "
        "'validation_ok': bool((draft.validation_report or {}).get('ok')), "
        "'package_path': draft.package_path, 'runtime_path': draft.runtime_path, "
        "'candidate_runtime': candidate.private_runtime_path if candidate else ''"
        "}))"
    )
    completed = compose_exec(
        ["python", "manage.py", "shell", "-c", code],
        user="10001:10001",
        timeout=180,
    )
    for line in completed.stdout.splitlines():
        if line.startswith(STATE_MARKER):
            return {str(k): str(v) for k, v in json.loads(line[len(STATE_MARKER) :]).items()}
    raise AssertionError(f"ZIP flow state query failed: {completed.stdout}\n{completed.stderr}")


def _assert_real_zip_worker(job_id: str) -> None:
    docker = shutil.which("docker")
    assert docker is not None
    args = [docker, *compose_args()]
    running = subprocess.run(  # noqa: S603 - fixed local E2E stack command
        [*args, "ps", "--status", "running", "zip-worker"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert running.returncode == 0, running.stderr
    assert "zip-worker" in running.stdout, running.stdout
    logs = subprocess.run(  # noqa: S603 - fixed local E2E stack command
        [*args, "logs", "--no-color", "--since", "15m", "zip-worker"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert logs.returncode == 0, logs.stderr
    assert job_id in logs.stdout, "zip-worker logs do not contain the extraction job id"


def _anonymous_runtime(browser: Browser, *, marker: str) -> tuple[str, str]:
    context = browser.new_context(
        ignore_https_errors=True,
        viewport={"width": 1280, "height": 900},
    )
    try:
        public = context.new_page()
        detail = public.goto(f"{BASE_URL}/en/games/{SLUG}/", wait_until="domcontentloaded")
        assert detail is not None and detail.status == 200
        assert GAME_NAME in public.content()
        play = public.goto(f"{BASE_URL}/en/games/{SLUG}/play/", wait_until="domcontentloaded")
        assert play is not None and play.status == 200
        runtime_url = public.locator("#game-frame").evaluate("el => el.dataset.src")
        assert runtime_url
        match = re.search(r"/v/([0-9a-f]{64})/", runtime_url)
        assert match is not None, runtime_url
        runtime_hash = match.group(1)
        runtime_page = context.new_page()
        runtime_page.goto(runtime_url, wait_until="domcontentloaded")
        content = runtime_page.content()
        assert f'data-runtime-marker="{marker}"' in content
        return runtime_hash, runtime_url
    finally:
        context.close()


def _cleanup(seed: dict[str, str]) -> None:
    lines = [
        "import shutil",
        "from pathlib import Path",
        "from django.conf import settings",
        "from apps.accounts.models import User",
        "from apps.catalog.models import (",
        "    Game, GameAsset, GameGenre, GameSlugHistory, GameTag, GameTranslation, GameVersion,",
        "    GameVersionAsset,",
        ")",
        "from apps.gameplay.models import GameSession",
        "from apps.pipeline.models import GameImportDraft, GameVersionCandidate, ZipExtractionJob",
        f"login = {seed['login']!r}",
        f"technical_id = {TECHNICAL_ID!r}",
        "game = Game.objects.filter(technical_id=technical_id).first()",
        "drafts = list(GameImportDraft.objects.filter(created_by__login=login))",
        "draft_ids = [item.id for item in drafts]",
        "candidates = list(GameVersionCandidate.objects.filter(draft_id__in=draft_ids))",
        "jobs = list(ZipExtractionJob.objects.filter(draft_id__in=draft_ids))",
        "paths = []",
        "paths.extend(item.package_path for item in drafts if item.package_path)",
        "paths.extend(item.runtime_path for item in drafts if item.runtime_path)",
        "paths.extend(item.private_runtime_path for item in candidates "
        "if item.private_runtime_path)",
        "paths.extend(item.source_path for item in jobs if item.source_path)",
        "paths.extend(item.result_path for item in jobs if item.result_path)",
        "GameImportDraft.objects.filter(id__in=draft_ids).update(game=None, version=None)",
        "GameVersionCandidate.objects.filter(draft_id__in=draft_ids).delete()",
        "GameImportDraft.objects.filter(id__in=draft_ids).delete()",
        "if game is not None:",
        "    game.publication_schedules.filter(requested_by__login=login).delete()",
        "    versions = list(GameVersion.objects.filter(game=game))",
        "    paths.extend(",
        "        str(Path(settings.ZIP_PUBLIC_RUNTIME_ROOT) / game.host_label / item.runtime_hash)",
        "        for item in versions",
        "        if item.runtime_hash",
        "    )",
        "    for asset in GameAsset.objects.filter(game=game):",
        "        asset.file.delete(save=False)",
        "        asset.delete()",
        "    for asset in GameVersionAsset.objects.filter(version__game=game):",
        "        asset.file.delete(save=False)",
        "    GameSlugHistory.objects.filter(game=game).delete()",
        "    GameTranslation.objects.filter(game=game).delete()",
        "    GameGenre.objects.filter(game=game).delete()",
        "    GameTag.objects.filter(game=game).delete()",
        "    GameSession.objects.filter(game_version__game=game).delete()",
        "    game.current_version = None",
        "    game.status = Game.STATUS_ARCHIVED",
        "    game.save(update_fields=['current_version', 'status'])",
        "    GameVersion.objects.filter(game=game).delete()",
        "for raw in paths:",
        "    path = Path(raw)",
        "    if path.is_dir():",
        "        shutil.rmtree(path, ignore_errors=True)",
        "    elif path.exists():",
        "        path.unlink(missing_ok=True)",
        "User.objects.filter(login=login).delete()",
        "print(" + repr(CLEANUP_MARKER) + " + 'ok')",
    ]
    completed = compose_exec(
        ["python", "manage.py", "shell", "-c", "\n".join(lines)],
        user="10001:10001",
        timeout=180,
    )
    if CLEANUP_MARKER + "ok" not in completed.stdout:
        raise AssertionError(f"ZIP flow cleanup failed: {completed.stdout}\n{completed.stderr}")


@pytest.fixture
def zip_flow_seed() -> dict[str, str]:
    seed = _seed_staff()
    try:
        yield seed
    finally:
        _cleanup(seed)


def test_real_zip_upload_publish_publish_next_rollback(
    page: Page, browser: Browser, tmp_path: Path, zip_flow_seed: dict[str, str]
) -> None:
    login_counter = _login_with_2fa(page, zip_flow_seed)
    first_zip = _package("1.0.0", "v1-marker", tmp_path / "v1.zip")
    second_zip = _package("1.1.0", "v2-marker", tmp_path / "v2.zip")

    first_draft = _upload_zip(page, first_zip)
    first_state = _state(first_draft)
    assert first_state["job_status"] == "completed"
    assert first_state["job_queue"] == "zip"
    assert first_state["job_task_id"]
    assert first_state["candidate_status"] == "ready_for_review"
    _assert_real_zip_worker(first_state["job_id"])

    # Walk the real Analysis → Card → Check pages before the mandatory review.
    page.locator('[data-testid="crm-wizard-next-card"]').click()
    page.wait_for_url(f"**/crm/wizard/{first_draft}/card/", wait_until="domcontentloaded")
    page.locator('[data-testid="crm-wizard-next-check"]').click()
    page.wait_for_url(f"**/crm/wizard/{first_draft}/check/", wait_until="domcontentloaded")

    # The first version cannot be published before the mandatory manual review.
    expect(page.locator('[data-testid="crm-wizard-not-ready"]')).to_contain_text(
        "обязательную ручную проверку"
    )
    expect(page.locator('[data-testid="crm-wizard-next-publish"]')).to_have_count(0)
    expect(page.locator('[data-testid="crm-wizard-manual-review-form"]')).to_be_visible()

    review_code, review_counter = _totp_value(zip_flow_seed["secret"], after=login_counter)
    for key in ("visual", "controls", "security", "localization", "score"):
        page.locator(f'[name="{key}"]').check()
    page.locator('[name="password"]').fill(zip_flow_seed["password"])
    page.locator('[name="totp_code"]').fill(review_code)
    with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
        page.locator('[data-testid="crm-wizard-manual-review-submit"]').click()
    page.wait_for_url(f"**/crm/wizard/{first_draft}/check/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-wizard-manual-review-complete"]')).to_contain_text(
        zip_flow_seed["login"]
    )
    expect(page.locator('[data-testid="crm-wizard-next-publish"]')).to_be_visible()

    # Real wizard publish form with a fresh TOTP; the product gate decides.
    page.locator('[data-testid="crm-wizard-next-publish"]').click()
    page.wait_for_url(f"**/crm/wizard/{first_draft}/publish/", wait_until="domcontentloaded")
    publish_code, publish_counter = _totp_value(zip_flow_seed["secret"], after=review_counter)
    page.locator('[data-testid="crm-wizard-publish-form"] [name="password"]').fill(
        zip_flow_seed["password"]
    )
    page.locator('[data-testid="crm-wizard-publish-form"] [name="totp_code"]').fill(publish_code)
    with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
        page.locator('[data-testid="crm-wizard-publish-submit"]').click()
    page.wait_for_url("**/crm/games/*/", wait_until="domcontentloaded")
    game_match = re.search(r"/crm/games/([0-9a-f-]{36})/", page.url)
    assert game_match is not None, page.url
    game_id = game_match.group(1)
    expect(page.locator('[data-testid="crm-card-current-version"]')).to_contain_text("1.0.0")

    # Separate anonymous context: public card/play and actual runtime v1.
    v1_hash, _v1_url = _anonymous_runtime(browser, marker="v1-marker")
    v1_state = _state(first_draft)
    assert v1_state["game_status"] == "published"
    assert v1_state["semver"] == "1.0.0"
    assert v1_state["current_version_id"] == v1_state["version_id"]
    assert v1_state["current_runtime_hash"] == v1_state["version_runtime_hash"] == v1_hash

    # Upload v2 through the real "new version" UI for the same game.
    page.goto(f"{BASE_URL}/crm/games/{game_id}/", wait_until="domcontentloaded")
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.locator('[data-testid="crm-upload-new-version"]').click()
    page.wait_for_url(
        re.compile(rf".*/crm/wizard/\?game_id={re.escape(game_id)}.*"),
        wait_until="domcontentloaded",
    )
    second_draft = _upload_zip(page, second_zip, game_id=game_id)
    second_state = _state(second_draft)
    assert second_state["job_status"] == "completed"
    assert second_state["job_queue"] == "zip"
    assert second_state["candidate_status"] == "ready_for_review"
    _assert_real_zip_worker(second_state["job_id"])

    # Pass the real Analysis → Card → Check pages for v2. No manual review is
    # required for an already-published game; it remains mandatory for v1.
    page.goto(f"{BASE_URL}/crm/wizard/{second_draft}/analysis/", wait_until="domcontentloaded")
    page.locator('[data-testid="crm-wizard-next-card"]').click()
    page.wait_for_url(f"**/crm/wizard/{second_draft}/card/", wait_until="domcontentloaded")
    page.locator('[data-testid="crm-wizard-next-check"]').click()
    page.wait_for_url(f"**/crm/wizard/{second_draft}/check/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-wizard-manual-review-not-required"]')).to_be_visible()

    # Confirm the schedule using a fresh TOTP. Scheduling v2
    # must leave the public version unchanged, including when cancelled.
    page.get_by_test_id("crm-wizard-next-publish").click()
    page.wait_for_url(f"**/crm/wizard/{second_draft}/publish/")
    due = datetime.now(UTC) + timedelta(hours=1)
    page.locator("#publish-at").fill(due.strftime("%Y-%m-%dT%H:%M"))
    schedule_code, schedule_counter = _totp_value(zip_flow_seed["secret"], after=publish_counter)
    page.get_by_test_id("crm-step-up-password").fill(zip_flow_seed["password"])
    page.get_by_test_id("crm-step-up-totp").fill(schedule_code)
    with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
        page.get_by_test_id("crm-schedule-submit").click()
    expect(page.get_by_test_id("crm-wizard-publish-error")).to_have_count(0)
    page.wait_for_url(f"**/crm/games/{game_id}/")
    expect(page.get_by_test_id("game-schedule")).to_contain_text("Запланирована")
    expect(page.get_by_test_id("crm-card-current-version")).to_contain_text("1.0.0")
    page.get_by_test_id("schedule-cancel").click()
    expect(page.get_by_test_id("game-schedule")).to_contain_text("Отменена")
    assert _state(second_draft)["current_version_id"] == v1_state["version_id"]

    if os.environ.get("BA_E2E_SCHEDULED_RELEASE") == "1":
        # Require a real Beat tick and default worker. Never fast-forward the
        # database, call the task inline or substitute a manual publication.
        page.goto(f"{BASE_URL}/crm/wizard/{second_draft}/publish/")
        code, step_up_counter = _totp_value(zip_flow_seed["secret"], after=schedule_counter)
        due = (datetime.now(UTC) + timedelta(minutes=2)).replace(second=0, microsecond=0)
        page.locator("#publish-at").fill(due.strftime("%Y-%m-%dT%H:%M"))
        page.get_by_test_id("crm-step-up-password").fill(zip_flow_seed["password"])
        page.get_by_test_id("crm-step-up-totp").fill(code)
        page.get_by_test_id("crm-schedule-submit").click()
        page.wait_for_url(f"**/crm/games/{game_id}/")
        schedule = page.get_by_test_id("game-schedule")
        expect(schedule).to_contain_text("Запланирована")
        expect(schedule).to_contain_text(due.strftime("%d.%m.%Y %H:%M UTC"))
        expect(page.get_by_test_id("crm-card-current-version")).to_contain_text("1.0.0")
        assert _anonymous_runtime(browser, marker="v1-marker")[0] == v1_hash
        remaining = (due - datetime.now(UTC)).total_seconds()
        if remaining > 0:
            page.wait_for_timeout(remaining * 1000)
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            page.reload(wait_until="domcontentloaded")
            if schedule.get_attribute("data-status") not in {"pending", "running"}:
                break
            page.wait_for_timeout(5000)
        expect(schedule).to_have_attribute("data-status", "published")
        expect(schedule).to_contain_text("Опубликована")
        expect(schedule.get_by_test_id("schedule-cancel")).to_have_count(0)
    else:
        # Explicit step-up, then publish v2 from the standard game card.
        step_up_counter = _step_up(
            page,
            zip_flow_seed,
            f"/crm/games/{game_id}/",
            after=schedule_counter,
        )
        page.goto(f"{BASE_URL}/crm/games/{game_id}/", wait_until="domcontentloaded")
        v2_row = page.locator('[data-testid="crm-version-row"]').filter(has_text="v1.1.0")
        expect(v2_row).to_be_visible()
        with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
            v2_row.locator('[data-testid="crm-publish-form"] button[type="submit"]').click()
        page.wait_for_url(f"**/crm/games/{game_id}/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-card-current-version"]')).to_contain_text("1.1.0")
    v2_hash, _v2_url = _anonymous_runtime(browser, marker="v2-marker")
    assert v2_hash != v1_hash
    v2_state = _state(second_draft)
    assert v2_state["game_status"] == "published"
    assert v2_state["semver"] == "1.1.0"
    assert v2_state["current_version_id"] == v2_state["version_id"]
    assert v2_state["current_runtime_hash"] == v2_state["version_runtime_hash"] == v2_hash

    # Step-up again, then roll back to v1 and verify the public runtime again.
    _step_up(
        page,
        zip_flow_seed,
        f"/crm/games/{game_id}/",
        after=step_up_counter,
    )
    page.goto(f"{BASE_URL}/crm/games/{game_id}/", wait_until="domcontentloaded")
    v1_row = page.locator('[data-testid="crm-version-row"]').filter(has_text="v1.0.0")
    expect(v1_row).to_be_visible()
    with page.expect_navigation(wait_until="domcontentloaded", timeout=120_000):
        v1_row.locator('[data-testid="crm-rollback-form"] button[type="submit"]').click()
    page.wait_for_url(f"**/crm/games/{game_id}/", wait_until="domcontentloaded")
    expect(page.locator('[data-testid="crm-card-current-version"]')).to_contain_text("1.0.0")
    rolled_hash, _rolled_url = _anonymous_runtime(browser, marker="v1-marker")
    assert rolled_hash == v1_hash
    rolled_state = _state(first_draft)
    assert rolled_state["game_status"] == "published"
    assert rolled_state["semver"] == "1.0.0"
    assert rolled_state["current_version_id"] == rolled_state["version_id"]
    assert rolled_state["current_runtime_hash"] == v1_hash

    # Anonymous visitors cannot reach CRM or wizard state.
    anon_context = browser.new_context(ignore_https_errors=True)
    try:
        anon = anon_context.new_page()
        anon.goto(f"{BASE_URL}/crm/", wait_until="domcontentloaded")
        assert "/en/auth/login/" in anon.url
        anon.goto(f"{BASE_URL}/crm/wizard/{first_draft}/check/", wait_until="domcontentloaded")
        assert "/en/auth/login/" in anon.url
        for private_path in (
            "/draft-runtime/not-a-token/index.html",
            f"/candidate-runtime/{uuid.uuid4()}/not-a-token/index.html",
        ):
            response = anon.goto(f"{BASE_URL}{private_path}", wait_until="domcontentloaded")
            assert response is not None and response.status == 404
    finally:
        anon_context.close()
