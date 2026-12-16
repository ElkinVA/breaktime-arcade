"""End-to-end production runtime gate: Nginx → Gunicorn → Django → PostgreSQL."""

# ruff: noqa: S603, S607

from __future__ import annotations

import importlib.util
import os
import shutil
import socket
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
NGINX_IMAGE = os.environ.get(
    "BA_TEST_NGINX",
    "nginxinc/nginx-unprivileged:1.29-alpine@sha256:"
    "0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6",
)
APP_IMAGE = os.environ.get("BA_RUNTIME_GATE_APP_IMAGE", "ba/app:dev")
PROD_DOMAIN = "portal-gate.test"
GAMES_DOMAIN = "gate.test"
HTTPS_PORT = 8443
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64
HASH_D = "d" * 64
HASH_E = "e" * 64
HASH_F = "f" * 64
HASH_G = "9" * 64
TOKEN = "SECRETTOKEN123"

pytestmark = pytest.mark.e2e

if os.environ.get("BA_E2E") != "1":
    pytest.skip(
        "BA_E2E не включён; задайте BA_E2E=1 для production runtime gate E2E",
        allow_module_level=True,
    )


@pytest.fixture(autouse=True)
def isolate_rate_limit_buckets() -> Iterator[None]:
    """The isolated production stack does not use the dev throttle cache."""
    yield


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("docker is required")
    result = subprocess.run(
        [docker, *args],
        capture_output=True,
        text=True,
        timeout=90,
    )
    if check and result.returncode != 0:
        raise AssertionError(
            f"docker {' '.join(args)} failed ({result.returncode})\n"
            f"stdout: {result.stdout[-2000:]}\nstderr: {result.stderr[-2000:]}"
        )
    return result


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _renderer() -> Any:
    path = ROOT / "infra/scripts/render_prod_nginx.py"
    spec = importlib.util.spec_from_file_location("render_prod_nginx_e2e", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _certs(directory: Path) -> None:
    directory.mkdir(parents=True)
    openssl = shutil.which("openssl")
    assert openssl is not None
    subprocess.run(
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "2",
            "-keyout",
            str(directory / "portal.key"),
            "-out",
            str(directory / "portal.crt"),
            "-subj",
            f"/CN={PROD_DOMAIN}",
            "-addext",
            f"subjectAltName=DNS:{PROD_DOMAIN}",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "2",
            "-keyout",
            str(directory / "games.key"),
            "-out",
            str(directory / "games.crt"),
            "-subj",
            f"/CN=*.{GAMES_DOMAIN}",
            "-addext",
            f"subjectAltName=DNS:*.{GAMES_DOMAIN},DNS:{GAMES_DOMAIN}",
        ],
        check=True,
        capture_output=True,
    )
    for path in directory.iterdir():
        path.chmod(0o644)


def _runtime_files(directory: Path) -> None:
    for label, runtime_hash, body in (
        ("gate-live", HASH_A, "current-a"),
        ("gate-live", HASH_B, "old-b"),
        ("gate-live", HASH_C, "candidate-c"),
        ("gate-hidden", HASH_D, "hidden-d"),
        ("gate-draft", HASH_F, "draft-f"),
        ("gate-archived", HASH_G, "archived-g"),
        ("other-label", HASH_E, "other-e"),
    ):
        target = directory / label / runtime_hash
        target.mkdir(parents=True, exist_ok=True)
        target.chmod(0o755)
        (target / "index.html").write_text(body, encoding="utf-8")
        (target / "index.html").chmod(0o644)
    (directory / "gate-live" / HASH_A / "assets").mkdir()
    (directory / "gate-live" / HASH_A / "assets" / "draft-runtime.png").write_text(
        "legitimate-asset", encoding="utf-8"
    )
    directory.chmod(0o755)


def _django_env(database_url: str, redis_url: str) -> dict[str, str]:
    return {
        "PYTHONPATH": "/app",
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": "integration-only-secret-key-0123456789",
        "DJANGO_ALLOWED_HOSTS": f"{PROD_DOMAIN},.{GAMES_DOMAIN}",
        "DATABASE_URL": database_url,
        "GAMES_DOMAIN": GAMES_DOMAIN,
        "PORTAL_ORIGIN": f"https://{PROD_DOMAIN}:{HTTPS_PORT}",
        "CSRF_TRUSTED_ORIGINS": f"https://{PROD_DOMAIN}:{HTTPS_PORT}",
        "BA_GAMES_FRAME_SRC": f"https://*.{GAMES_DOMAIN}:{HTTPS_PORT}",
        "CANDIDATE_PREVIEW_HOST": f"preview.{GAMES_DOMAIN}",
        "REDIS_CACHE_URL": redis_url,
        "REDIS_THROTTLE_URL": "redis://gate-redis-throttle:6379/0",
        "CELERY_BROKER_URL": redis_url,
        "EMAIL_HOST": "synthetic.invalid",
        "EMAIL_USER": "integration",
        "EMAIL_PASSWORD": "integration",
        "DEFAULT_FROM_EMAIL": f"no-reply@{PROD_DOMAIN}",
        # Production legal versions are fail-closed; this gate test must boot
        # with a synthetic approved pair, not the draft defaults.
        "TERMS_VERSION": "gate-terms-v1",
        "PRIVACY_VERSION": "gate-privacy-v1",
        # Production settings fail closed without an owner DR contract. This
        # isolated gate test supplies synthetic values; it never contacts S3.
        "BACKUP_PASSPHRASE": "gate-integration-backup-passphrase-001",
        "BACKUP_KEY_ID": "gate-integration",
        "BACKUP_TARGET_URI": "s3://gate-integration/backups",
        "S3_ENDPOINT": "https://s3.gate.invalid",
        "S3_ACCESS_KEY": "gate-integration-access",
        "S3_SECRET_KEY": "gate-integration-secret",
    }


def _run_app(
    env: dict[str, str],
    *args: str,
    check: bool = True,
    mounts: tuple[tuple[Path, str], ...] = (),
) -> subprocess.CompletedProcess[str]:
    command = ["run", "--rm", "--network", env["_NETWORK"], "-v", f"{ROOT}:/app", "-w", "/app"]
    for source, target in mounts:
        command.extend(["-v", f"{source}:{target}"])
    for key, value in env.items():
        if not key.startswith("_"):
            command.extend(["-e", f"{key}={value}"])
    command.extend(["--entrypoint", "/opt/venv/bin/python", APP_IMAGE, *args])
    return _docker(*command, check=check)


def _create_data(env: dict[str, str], candidate_id: str, script: Path) -> None:
    script.write_text(
        f"""\
import json
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
import django
django.setup()
from apps.catalog.models import Game, GameVersion, Genre
from apps.pipeline.models import GameVersionCandidate
HASH_A = {"a" * 64!r}
HASH_B = {"b" * 64!r}
HASH_C = {"c" * 64!r}
HASH_D = {"d" * 64!r}
HASH_E = {"e" * 64!r}
HASH_F = {"f" * 64!r}
HASH_G = {"9" * 64!r}
def version(game, semver, runtime_hash):
    return GameVersion.objects.create(
        game=game, semver=semver, package_hash="1" * 64,
        runtime_hash=runtime_hash, sdk_version="1.1.0", size_bytes=10,
        manifest={{}}, supported_languages=["en"],
        validation_report={{"ok": True, "summary": {{"blocker": 0}}}},
        e2e_report={{"passed": True, "playwright": True}},
    )
genre, _ = Genre.objects.get_or_create(code="gate-int")
live = Game.objects.create(technical_id="gate_live", host_label="gate-live",
    slug="gate-live", primary_genre=genre, status=Game.STATUS_PUBLISHED)
a = version(live, "1.0.0", HASH_A)
version(live, "0.9.0", HASH_B)
c = version(live, "2.0.0", HASH_C)
live.current_version = a
live.save(update_fields=["current_version"])
GameVersionCandidate.objects.create(game=live, version=c, status=GameVersionCandidate.STATUS_READY,
    package_hash="2" * 64, runtime_hash=HASH_C, private_runtime_path="/tmp/private-candidate")
hidden = Game.objects.create(technical_id="gate_hidden", host_label="gate-hidden",
    slug="gate-hidden", primary_genre=genre, status=Game.STATUS_HIDDEN)
hidden_version = version(hidden, "1.0.0", HASH_D)
hidden.current_version = hidden_version
hidden.save(update_fields=["current_version"])
draft = Game.objects.create(technical_id="gate_draft", host_label="gate-draft",
    slug="gate-draft", primary_genre=genre, status=Game.STATUS_DRAFT)
draft_version = version(draft, "1.0.0", HASH_F)
draft.current_version = draft_version
draft.save(update_fields=["current_version"])
archived = Game.objects.create(technical_id="gate_archived", host_label="gate-archived",
    slug="gate-archived", primary_genre=genre, status=Game.STATUS_ARCHIVED)
archived_version = version(archived, "1.0.0", HASH_G)
archived.current_version = archived_version
archived.save(update_fields=["current_version"])
other = Game.objects.create(technical_id="gate_other", host_label="other-label",
    slug="gate-other", primary_genre=genre, status=Game.STATUS_PUBLISHED)
e = version(other, "1.0.0", HASH_E)
other.current_version = e
other.save(update_fields=["current_version"])
print("GATE_DATA=" + json.dumps({{"live": str(live.id), "candidate": {candidate_id!r}}}))
""",
        encoding="utf-8",
    )
    script.chmod(0o644)
    result = _run_app(
        env,
        "/tmp/create_gate_data.py",
        mounts=((script, "/tmp/create_gate_data.py"),),
    )
    assert "GATE_DATA=" in result.stdout, result.stdout + result.stderr


def _switch_current(env: dict[str, str], runtime_hash: str, script: Path) -> None:
    script.write_text(
        f"""\
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
import django
django.setup()
from apps.catalog.models import Game, GameVersion
game = Game.objects.get(technical_id="gate_live")
version = GameVersion.objects.get(game=game, runtime_hash={runtime_hash!r})
game.current_version = version
game.save(update_fields=["current_version"])
print("SWITCHED=" + version.runtime_hash)
""",
        encoding="utf-8",
    )
    script.chmod(0o644)
    result = _run_app(
        env,
        "/tmp/switch_current.py",
        mounts=((script, "/tmp/switch_current.py"),),
    )
    assert "SWITCHED=" in result.stdout, result.stdout + result.stderr


def _fetch(
    port: int, host: str, path: str, *, path_as_is: bool = False, headers: tuple[str, ...] = ()
) -> tuple[str, str, float]:
    body = Path("/tmp") / f"gate-body-{uuid.uuid4().hex}"
    args = ["curl", "-k", "-sS", "--max-time", "8"]
    if path_as_is:
        args.append("--path-as-is")
    for header in headers:
        args.extend(["-H", header])
    args.extend(
        [
            "--resolve",
            f"{host}:{port}:127.0.0.1",
            "-o",
            str(body),
            "-w",
            "%{http_code}",
            f"https://{host}:{port}{path}",
        ]
    )
    started = time.monotonic()
    result = subprocess.run(args, capture_output=True, text=True)
    elapsed = time.monotonic() - started
    text = body.read_text(encoding="utf-8") if body.exists() else ""
    body.unlink(missing_ok=True)
    return result.stdout.strip(), text, elapsed


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl is required")
def test_production_runtime_gate_end_to_end(tmp_path: Path) -> None:
    """One command proves the real production runtime gate path."""
    if _docker("image", "inspect", APP_IMAGE, check=False).returncode != 0:
        pytest.fail(f"{APP_IMAGE} is not built; run make build first")

    network = f"ba-gate-e2e-{uuid.uuid4().hex[:10]}"
    db_name = f"{network}-db"
    cache_name = f"{network}-redis-cache"
    throttle_name = f"{network}-redis-throttle"
    web_name = f"{network}-gunicorn"
    nginx_name = f"{network}-nginx"
    certs = tmp_path / "certs"
    runtime = tmp_path / "runtime"
    _certs(certs)
    _runtime_files(runtime)
    config = tmp_path / "prod.conf"
    rendered = _renderer().render(
        (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8"),
        {
            "PROD_DOMAIN": PROD_DOMAIN,
            "GAMES_DOMAIN": GAMES_DOMAIN,
            "PORTAL_ORIGIN": f"https://{PROD_DOMAIN}:{HTTPS_PORT}",
            "PROD_HTTPS_PORT": str(HTTPS_PORT),
            "SSL_CERT": "/etc/nginx/certs/portal.crt",
            "SSL_KEY": "/etc/nginx/certs/portal.key",
            "GAMES_SSL_CERT": "/etc/nginx/certs/games.crt",
            "GAMES_SSL_KEY": "/etc/nginx/certs/games.key",
        },
    )
    config.write_text(rendered, encoding="utf-8")
    config.chmod(0o644)
    candidate_id = str(uuid.uuid4())
    env = _django_env(
        f"postgres://ba:ba@{db_name}:5432/ba_gate",
        f"redis://{cache_name}:6379/1",
    )
    env["_NETWORK"] = network
    script = tmp_path / "create_gate_data.py"
    _docker("network", "create", network)
    try:
        _docker(
            "run",
            "-d",
            "--rm",
            "--name",
            db_name,
            "--network",
            network,
            "-e",
            "POSTGRES_DB=ba_gate",
            "-e",
            "POSTGRES_USER=ba",
            "-e",
            "POSTGRES_PASSWORD=ba",
            "postgres:18",
        )
        _docker(
            "run",
            "-d",
            "--rm",
            "--name",
            cache_name,
            "--network",
            network,
            "--network-alias",
            "gate-redis-cache",
            "redis:8-alpine",
        )
        _docker(
            "run",
            "-d",
            "--rm",
            "--name",
            throttle_name,
            "--network",
            network,
            "--network-alias",
            "gate-redis-throttle",
            "redis:8-alpine",
        )
        for _ in range(60):
            if (
                _docker(
                    "exec",
                    db_name,
                    "pg_isready",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "ba",
                    "-d",
                    "ba_gate",
                    check=False,
                ).returncode
                == 0
            ):
                break
            time.sleep(0.5)
        else:
            pytest.fail("postgres did not become ready")
        _run_app(env, "manage.py", "migrate", "--noinput")
        _create_data(env, candidate_id, script)

        web_env = dict(env)
        command = [
            "run",
            "-d",
            "--rm",
            "--name",
            web_name,
            "--network",
            network,
            "--network-alias",
            "web-proxy",
            "-v",
            f"{ROOT}:/app",
            "-w",
            "/app",
        ]
        for key, value in web_env.items():
            if not key.startswith("_"):
                command.extend(["-e", f"{key}={value}"])
        command.extend(
            [
                "--entrypoint",
                "/opt/venv/bin/gunicorn",
                APP_IMAGE,
                "config.wsgi:application",
                "--bind",
                "0.0.0.0:8000",
                "--workers",
                "1",
                "--timeout",
                "30",
                "--keep-alive",
                "0",
                "--access-logfile",
                "-",
                "--error-logfile",
                "-",
            ]
        )
        _docker(*command)
        port = _free_port()
        _docker(
            "run",
            "-d",
            "--rm",
            "--name",
            nginx_name,
            "--network",
            network,
            "-p",
            f"127.0.0.1:{port}:8443",
            "-v",
            f"{config}:/etc/nginx/nginx.conf:ro",
            "-v",
            f"{certs}:/etc/nginx/certs:ro",
            "-v",
            f"{runtime}:/app/runtime:ro",
            NGINX_IMAGE,
        )

        def fetch(host: str, path: str, **kwargs: Any) -> tuple[str, str, float]:
            return _fetch(port, host, path, **kwargs)

        for _ in range(60):
            code, _body, _elapsed = fetch(PROD_DOMAIN, "/healthz")
            if code == "200":
                break
            time.sleep(0.5)
        else:
            pytest.fail("production nginx/gate did not become ready")

        live_host = f"gate-live.{GAMES_DOMAIN}"
        for _ in range(60):
            code, body, _elapsed = fetch(live_host, f"/v/{HASH_A}/index.html")
            if code == "200" and body == "current-a":
                break
            time.sleep(0.5)
        else:
            pytest.fail(f"runtime gate did not become ready: {code} {body[:200]}")
        assert fetch(live_host, f"/v/{HASH_A}/index.html")[:2] == ("200", "current-a")
        code, body, _elapsed = fetch(live_host, f"/v/{HASH_B}/index.html")
        assert code == "403"
        assert "old-b" not in body
        code, body, _elapsed = fetch(live_host, f"/v/{HASH_C}/index.html")
        assert code == "403"
        assert "candidate-c" not in body
        code, body, _elapsed = fetch(f"gate-hidden.{GAMES_DOMAIN}", f"/v/{HASH_D}/index.html")
        assert code == "403"
        assert "hidden-d" not in body
        for host, runtime_hash, body_text in (
            (f"gate-draft.{GAMES_DOMAIN}", HASH_F, "draft-f"),
            (f"gate-archived.{GAMES_DOMAIN}", HASH_G, "archived-g"),
        ):
            code, body, _elapsed = fetch(host, f"/v/{runtime_hash}/index.html")
            assert code == "403"
            assert body_text not in body
        code, body, _elapsed = fetch(live_host, f"/v/{HASH_E}/index.html")
        assert code == "403"
        assert "other-e" not in body
        assert fetch(f"unknown.{GAMES_DOMAIN}", f"/v/{HASH_A}/index.html")[0] in {"403", "404"}
        nested_code, nested_body, _elapsed = fetch(f"nested.{live_host}", f"/v/{HASH_A}/index.html")
        assert nested_code in {"000", "403", "404"}
        assert "current-a" not in nested_body
        assert fetch(live_host, f"/v/{HASH_A[:12]}/index.html")[0] == "404"
        assert fetch(live_host, f"/v/{HASH_A.upper()}/index.html")[0] == "404"
        for path, allowed in (
            (f"/v/{HASH_A}/../{HASH_B}/index.html", {"403"}),
            (f"/v/{HASH_A}/%2e%2e/{HASH_B}/index.html", {"403"}),
            (f"/v/{HASH_A}/%2E%2e/{HASH_B}/index.html", {"403"}),
            (f"/v/{HASH_A}/%2f{HASH_B}/index.html", {"403"}),
            (f"/v/{HASH_A}/%5c{HASH_B}/index.html", {"403"}),
            (f"/v/{HASH_A}\\..\\{HASH_B}/index.html", {"403", "404"}),
            (f"/v/{HASH_A}//index.html", {"403"}),
            (f"/v/{HASH_A}/%00/index.html", {"400", "403"}),
        ):
            code, body, _elapsed = fetch(live_host, path, path_as_is=True)
            assert code in allowed, (path, code, body)
            assert "old-b" not in body
        spoof = fetch(
            live_host,
            f"/v/{HASH_A}/index.html",
            headers=(
                "X-Internal-Runtime-Gate: 0",
                "X-Original-Host: evil.invalid",
                f"X-Original-URI: /v/{HASH_B}/index.html",
            ),
        )
        assert spoof[:2] == ("200", "current-a")
        for host in (PROD_DOMAIN, live_host):
            code, body, _elapsed = fetch(host, "/_runtime_gate")
            assert code == "404"
            assert "current-a" not in body
            code, body, _elapsed = fetch(host, "/internal/runtime-gate")
            assert code == "404"
            assert "current-a" not in body
            code, body, _elapsed = fetch(
                host, f"/candidate-runtime/{candidate_id}/{TOKEN}/index.html"
            )
            assert code == "404"
            assert TOKEN not in body
            code, body, _elapsed = fetch(host, f"/draft-runtime/{TOKEN}/index.html")
            assert code == "404"
            assert TOKEN not in body
        assert fetch(live_host, f"/v/{HASH_A}/assets/draft-runtime.png")[:2] == (
            "200",
            "legitimate-asset",
        )
        code, body, _elapsed = _fetch(
            port,
            live_host,
            f"/v/{HASH_A}/index.html?probe=QUERYMARKER",
        )
        assert (code, body) == ("200", "current-a")

        # A current-version switch must change the allowed hash immediately.
        switch_script = tmp_path / "switch_current.py"
        _switch_current(env, HASH_B, switch_script)
        assert fetch(live_host, f"/v/{HASH_A}/index.html")[0] == "403"
        assert fetch(live_host, f"/v/{HASH_B}/index.html")[:2] == ("200", "old-b")
        _switch_current(env, HASH_A, switch_script)
        assert fetch(live_host, f"/v/{HASH_A}/index.html")[:2] == ("200", "current-a")
        assert fetch(live_host, f"/v/{HASH_B}/index.html")[0] == "403"

        # Redis outage: the exact gate route must not depend on the language
        # cache, and no version may leak while Redis is down.
        _docker("pause", cache_name)
        code, body, elapsed = fetch(live_host, f"/v/{HASH_A}/index.html")
        assert (code, body) == ("200", "current-a")
        assert elapsed < 3
        assert fetch(live_host, f"/v/{HASH_B}/index.html")[0] == "403"
        assert fetch(f"gate-hidden.{GAMES_DOMAIN}", f"/v/{HASH_D}/index.html")[0] == "403"
        _docker("unpause", cache_name)
        _docker("stop", cache_name)
        code, body, elapsed = fetch(live_host, f"/v/{HASH_A}/index.html")
        assert (code, body) == ("200", "current-a")
        assert elapsed < 3
        assert fetch(live_host, f"/v/{HASH_B}/index.html")[0] == "403"

        # PostgreSQL is the authorization source of truth. Restore a cache
        # first so this scenario isolates the database failure; if PostgreSQL
        # is unavailable the gate must fail closed, never serve a runtime.
        _docker("rm", "-f", cache_name, check=False)
        _docker(
            "run",
            "-d",
            "--rm",
            "--name",
            cache_name,
            "--network",
            network,
            "--network-alias",
            "gate-redis-cache",
            "redis:8-alpine",
        )
        _docker("stop", db_name)
        code, body, elapsed = fetch(live_host, f"/v/{HASH_A}/index.html")
        assert code != "200"
        assert code != "000"
        assert "current-a" not in body
        assert elapsed < 8

        # Capture Gunicorn logs before stopping the --rm container.
        gunicorn_logs = _docker("logs", web_name).stdout

        # Gate endpoint itself unavailable: nginx must deny, not serve assets.
        _docker("stop", web_name)
        code, body, elapsed = fetch(live_host, f"/v/{HASH_A}/index.html")
        assert code != "200"
        assert "current-a" not in body
        assert elapsed < 10

        nginx_logs = _docker("logs", nginx_name).stdout
        access = [line for line in nginx_logs.splitlines() if line.startswith('{"time"')]
        assert access
        assert any('"uri":"[redacted]"' in line for line in access)
        assert all(TOKEN not in line for line in access)
        assert all(HASH_A not in line for line in access)
        assert all(HASH_D not in line for line in access)
        assert all("QUERYMARKER" not in line for line in access)
        assert all('"request_id":""' not in line for line in access)
        assert TOKEN not in gunicorn_logs
    finally:
        _docker("unpause", cache_name, check=False)
        _docker("unpause", throttle_name, check=False)
        for name in (nginx_name, web_name, cache_name, throttle_name, db_name):
            _docker("stop", name, check=False)
        _docker("network", "rm", network, check=False)
