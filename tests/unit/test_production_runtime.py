"""Production runtime contract tests (ARCADE-PRODUCTION-RUNTIME-FOUNDATION-001)."""

# ruff: noqa: S603, S607

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
PRODUCT_SHA = "0123456789abcdef0123456789abcdef01234567"
SECOND_SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
THIRD_SHA = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
PROD_DOMAIN = "portal.breaktime-prod.net"
GAMES_DOMAIN = "breaktime-runtime.net"
HTTPS_PORT = "18443"
HTTP_PORT = "18080"


class _Loader(yaml.SafeLoader):
    """SafeLoader with Compose merge tags."""


def _override(loader: Any, node: Any) -> list[Any]:
    return loader.construct_sequence(node, deep=True)


_Loader.add_constructor("!override", _override)
_Loader.add_constructor("!reset", _override)


def _load(name: str) -> dict[str, Any]:
    return yaml.load((ROOT / name).read_text(encoding="utf-8"), Loader=_Loader) or {}


def _renderer() -> Any:
    path = ROOT / "infra/scripts/render_prod_nginx.py"
    spec = importlib.util.spec_from_file_location("render_prod_nginx_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _free_tcp_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


RENDER_ENV = {
    "PROD_DOMAIN": PROD_DOMAIN,
    "GAMES_DOMAIN": GAMES_DOMAIN,
    "PORTAL_ORIGIN": f"https://{PROD_DOMAIN}:{HTTPS_PORT}",
    "PROD_HTTPS_PORT": HTTPS_PORT,
    "SSL_CERT": "/etc/nginx/certs/portal/fullchain.pem",
    "SSL_KEY": "/etc/nginx/certs/portal/privkey.pem",
    "GAMES_SSL_CERT": "/etc/nginx/certs/games/fullchain.pem",
    "GAMES_SSL_KEY": "/etc/nginx/certs/games/privkey.pem",
}


def _write_exe(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _openssl(*args: str) -> None:
    subprocess.run(["openssl", *args], check=True, capture_output=True, text=True)


def _certs(tmp_path: Path, *, self_signed: bool = False) -> Path:
    if shutil.which("openssl") is None:
        pytest.skip("openssl is required for certificate tests")
    directory = tmp_path / "certs"
    portal = directory / "portal"
    games = directory / "games"
    portal.mkdir(parents=True)
    games.mkdir()
    portal_ext = tmp_path / "portal.ext"
    games_ext = tmp_path / "games.ext"
    portal_ext.write_text(f"subjectAltName=DNS:{PROD_DOMAIN}\n", encoding="utf-8")
    games_ext.write_text(f"subjectAltName=DNS:*.{GAMES_DOMAIN}\n", encoding="utf-8")

    if self_signed:
        for name, subject, ext in (
            ("portal", f"/CN={PROD_DOMAIN}", portal_ext),
            ("games", f"/CN=*.{GAMES_DOMAIN}", games_ext),
        ):
            _openssl(
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "2",
                "-subj",
                subject,
                "-addext",
                ext.read_text(encoding="utf-8").strip(),
                "-keyout",
                str(directory / name / "privkey.pem"),
                "-out",
                str(directory / name / "fullchain.pem"),
            )
    else:
        ca_key = directory / "ca-key.pem"
        ca_cert = directory / "ca.pem"
        _openssl(
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "2",
            "-subj",
            "/CN=Breaktime Test CA",
            "-keyout",
            str(ca_key),
            "-out",
            str(ca_cert),
        )
        for name, subject, ext in (
            ("portal", f"/CN={PROD_DOMAIN}", portal_ext),
            ("games", f"/CN=*.{GAMES_DOMAIN}", games_ext),
        ):
            key = directory / name / "privkey.pem"
            csr = directory / name / "request.csr"
            cert = directory / name / "fullchain.pem"
            _openssl(
                "req",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-subj",
                subject,
                "-keyout",
                str(key),
                "-out",
                str(csr),
            )
            _openssl(
                "x509",
                "-req",
                "-in",
                str(csr),
                "-CA",
                str(ca_cert),
                "-CAkey",
                str(ca_key),
                "-CAcreateserial",
                "-days",
                "2",
                "-extfile",
                str(ext),
                "-out",
                str(cert),
            )
    for key in portal.glob("privkey.pem"):
        key.chmod(0o644)
    for key in games.glob("privkey.pem"):
        key.chmod(0o644)
    return directory


def _valid_env(certs: Path) -> dict[str, str]:
    return {
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DEBUG": "False",
        "BA_NOINDEX": "False",
        "DJANGO_SECRET_KEY": "0123456789abcdef" * 5,
        "DJANGO_ALLOWED_HOSTS": f"{PROD_DOMAIN},127.0.0.1,web",
        "ADMIN_URL_PREFIX": "crm-test-012345/",
        "PORTAL_ORIGIN": f"https://{PROD_DOMAIN}:{HTTPS_PORT}",
        "PROD_DOMAIN": PROD_DOMAIN,
        "GAMES_DOMAIN": GAMES_DOMAIN,
        "BA_GAMES_FRAME_SRC": f"https://*.{GAMES_DOMAIN}:{HTTPS_PORT}",
        "CSRF_TRUSTED_ORIGINS": f"https://{PROD_DOMAIN}:{HTTPS_PORT}",
        "PROXY_SUBNET": "172.30.250.0/28",
        "TRUSTED_PROXY_IPS": "172.30.250.0/28",
        "PROD_BIND_IP": "127.0.0.1",
        "PROD_HTTP_PORT": HTTP_PORT,
        "PROD_HTTPS_PORT": HTTPS_PORT,
        "TLS_CERT_DIR": str(certs),
        "SSL_CERT": "/etc/nginx/certs/portal/fullchain.pem",
        "SSL_KEY": "/etc/nginx/certs/portal/privkey.pem",
        "GAMES_SSL_CERT": "/etc/nginx/certs/games/fullchain.pem",
        "GAMES_SSL_KEY": "/etc/nginx/certs/games/privkey.pem",
        "POSTGRES_DB": "breaktime",
        "POSTGRES_USER": "breaktime",
        "POSTGRES_PASSWORD": "prod-password-0123456789",
        "DATABASE_URL": "postgres://breaktime:prod-password-0123456789@db:5432/breaktime",
        "DB_POOL_ENABLED": "True",
        "DB_POOL_MIN": "2",
        "DB_POOL_MAX": "8",
        "REDIS_CACHE_URL": "redis://redis-cache:6379/1",
        "REDIS_BROKER_URL": "redis://redis-broker:6379/2",
        "CELERY_BROKER_URL": "redis://redis-broker:6379/2",
        "REDIS_THROTTLE_URL": "redis://redis-throttle:6379/0",
        "CELERY_ZIP_BROKER_URL": "redis://redis-zip:6379/0",
        "EMAIL_HOST": "smtp.breaktime-prod.net",
        "EMAIL_PORT": "587",
        "EMAIL_USER": "smtp-user",
        "EMAIL_PASSWORD": "smtp-password",
        "EMAIL_USE_TLS": "True",
        "DEFAULT_FROM_EMAIL": f"no-reply@{PROD_DOMAIN}",
        "TERMS_VERSION": "v1",
        "PRIVACY_VERSION": "p1",
        "LEGAL_TERMS_URL": "/legal/terms/",
        "LEGAL_PRIVACY_URL": "/legal/privacy/",
        "NICKNAME_HMAC_KEY": "0123456789abcdef" * 2,
        "HIBP_ENABLED": "True",
        "BROWSER_AUTOTEST_ENABLED": "True",
        "PUBLISH_REQUIRE_BROWSER_AUTOTEST": "True",
        "BROWSER_AUTOTEST_INSECURE_TLS": "False",
        "BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS": "604800",
        "BA_BACKUP_CHECK_ENABLED": "True",
        "BACKUP_ENCRYPTION_REQUIRED": "True",
        "BACKUP_UPLOAD_REQUIRED": "True",
        "BACKUP_REQUIRE_RESTORE_VERIFICATION": "True",
        "BACKUP_TARGET_URI": "s3://drill-bucket/backups",
        "BACKUP_PASSPHRASE": "drill-only-passphrase",
        "BACKUP_PASSPHRASE_HOST_FILE": "",
        "BACKUP_PASSPHRASE_FILE": "",
        "BACKUP_KEY_ID": "v1",
        "BACKUP_COMMAND_TIMEOUT_SECONDS": "3600",
        "BACKUP_RUNNING_STALE_HOURS": "2",
        "BACKUP_READINESS_HASH_TTL_SECONDS": "300",
        "BACKUP_VERIFY_MAX_AGE_HOURS": "48",
        "S3_ENDPOINT": "https://synthetic.invalid",
        "S3_REGION": "",
        "S3_ACCESS_KEY": "synthetic-access-key",
        "S3_SECRET_KEY": "synthetic-secret-key",
        "SENTRY_DSN": "",
        "SENTRY_ENV": "production",
        "CDN_BASE_URL": "",
        "IMAGE_TAG": "",
        "RELEASE_GIT_REF": "main",
        "UV_VERSION": "0.9.0",
        "PYTHON_IMAGE": "python:3.14-slim-bookworm@sha256:" + "0" * 64,
        "NODE_IMAGE": "node:22-bookworm-slim@sha256:" + "0" * 64,
        "ZIP_QUOTA_STATE_ROOT": "/var/ba/zip/quota",
        "ZIP_STORAGE_QUOTA_BYTES": "2147483648",
        "ZIP_STORAGE_MIN_FREE_BYTES": "157286400",
        "ZIP_QUOTA_RESERVATION_TTL_SECONDS": "3600",
        "ZIP_STAGING_TTL_SECONDS": "3600",
        "ZIP_COMPLETED_TTL_SECONDS": "86400",
        "ZIP_JOB_STALE_SECONDS": "600",
        "ZIP_RUNTIME_ORPHAN_TTL_SECONDS": "86400",
    }


def _write_env(tmp_path: Path, certs: Path, **overrides: str) -> Path:
    values = _valid_env(certs)
    values.update(overrides)
    path = tmp_path / "production.env"
    path.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
    )
    path.chmod(0o600)
    return path


def _fake_tools(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    git = bin_dir / "git"
    curl = bin_dir / "curl"
    _write_exe(
        docker,
        """#!/usr/bin/env bash
printf 'IMAGE_TAG=%s %s\\n' "${IMAGE_TAG:-}" "$*" >> "$FAKE_CALL_LOG"
if [[ "$*" == "compose version --short" ]]; then printf '5.7.1\\n'; exit 0; fi
if [[ "$*" == *" ps "* && "$*" == *" --status "* && "$*" == *" --services"* ]]; then
  for service in ${FAKE_RUNNING_SERVICES:-}; do printf '%s\\n' "$service"; done
  exit 0
fi
if [[ "$*" == image\\ inspect* && "${FAKE_IMAGE_MISSING:-0}" == "1" ]]; then exit 1; fi
if [[ -n "${FAKE_DOCKER_FAIL_ON:-}" && "$*" == *"$FAKE_DOCKER_FAIL_ON"* ]]; then exit 1; fi
exit 0
""",
    )
    _write_exe(
        git,
        """#!/usr/bin/env bash
printf 'git %s\\n' "$*" >> "$FAKE_CALL_LOG"
sha="${FAKE_GIT_SHA:-0123456789abcdef0123456789abcdef01234567}"
case "$*" in
  "rev-parse HEAD") printf '%s\\n' "$sha" ;;
  "status --porcelain") printf '%s' "${FAKE_GIT_STATUS:-}" ;;
  rev-parse\\ --verify*) printf '%s\\n' "$sha" ;;
  "symbolic-ref --short -q HEAD") printf '%s\\n' "${FAKE_GIT_BRANCH:-main}" ;;
  *) exit 0 ;;
esac
""",
    )
    _write_exe(
        curl,
        """#!/usr/bin/env bash
printf 'curl %s\\n' "$*" >> "$FAKE_CALL_LOG"
if [[ -n "${FAKE_CURL_FAIL_ON:-}" ]]; then
  if [[ "$*" == *"$FAKE_CURL_FAIL_ON"* ]]; then printf '500'; exit 0; fi
fi
case "$*" in
  *unknown.invalid*) printf '000' ;;
  *healthz*|*readyz*|*/en/*|*/static/*) printf '200' ;;
  *breaktime-runtime.net*) printf '404' ;;
  *http://*) printf '308' ;;
  *) printf '200' ;;
esac
""",
    )
    return bin_dir, docker, git, curl


def _script_env(
    tmp_path: Path,
    certs: Path,
    env_file: Path,
    tools: tuple[Path, Path, Path, Path],
    **overrides: str,
) -> dict[str, str]:
    bin_dir, docker, git, curl = tools
    env = dict(os.environ)
    env.update(
        {
            "PATH": f"{bin_dir}:{env.get('PATH', '')}",
            "BA_REPO_ROOT": str(ROOT),
            "PROD_ENV_FILE": str(env_file),
            "RELEASE_STATE_DIR": str(tmp_path / "state"),
            "DOCKER_BIN": str(docker),
            "GIT_BIN": str(git),
            "CURL_BIN": str(curl),
            "PYTHON_BIN": sys.executable,
            "OPENSSL_BIN": shutil.which("openssl") or "openssl",
            "PROD_NGINX_RENDER_PATH": str(tmp_path / "prod.conf"),
            "FAKE_CALL_LOG": str(tmp_path / "calls.log"),
            "FAKE_GIT_SHA": PRODUCT_SHA,
            "FAKE_GIT_BRANCH": "main",
        }
    )
    env.update(overrides)
    return env


def _run_script(
    name: str,
    args: list[str],
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(ROOT / "infra/scripts" / name), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
    )


def _calls(tmp_path: Path) -> str:
    path = tmp_path / "calls.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _write_state(tmp_path: Path, lines: list[str]) -> Path:
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    path = state / "releases.log"
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    path.chmod(0o600)
    return path


def _write_pending(
    tmp_path: Path,
    *,
    tag: str = f"sha-{PRODUCT_SHA}",
    sha: str = PRODUCT_SHA,
    last_good: str = f"sha-{SECOND_SHA}",
    phase: str = "post_services",
    started: str = "2026-12-02T00:00:00Z",
) -> Path:
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    path = state / "pending-release"
    path.write_text(f"{tag}|{sha}|{last_good}|{phase}|{started}\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _pending(tmp_path: Path) -> dict[str, str]:
    path = tmp_path / "state/pending-release"
    fields = path.read_text(encoding="utf-8").strip().split("|")
    return {
        "tag": fields[0],
        "sha": fields[1],
        "last_good": fields[2],
        "phase": fields[3],
        "started": fields[4],
    }


# --- Compose/YAML contract -------------------------------------------------


def test_production_overlay_contract() -> None:
    prod = _load("compose.prod.yml")
    services = prod["services"]

    assert prod["name"] == "breaktime-arcade-prod"
    for name in ("web", "worker", "beat", "backup", "restore-check"):
        assert services[name]["env_file"] == ["${PROD_ENV_FILE:-.env.production}"]
        assert services[name]["environment"]["BA_SETTINGS_PROFILE"] == "production"
        assert services[name]["image"].startswith("ba/app:${IMAGE_TAG:?")
        assert "secrets" not in services[name]
        assert "backup_secret_data:/run/backup-secret:ro" in services[name]["volumes"]
    assert services["backup-secret-init"]["secrets"] == ["backup_passphrase"]
    assert services["backup-secret-init"]["profiles"] == ["backup-secret-init"]
    assert services["backup-secret-init"]["volumes"] == ["backup_secret_data:/run/backup-secret"]
    assert "backup_secret_data" in prod["volumes"]
    assert prod["secrets"]["backup_passphrase"]["file"] == (
        "${BACKUP_PASSPHRASE_HOST_FILE:-./infra/backup-secrets/empty}"
    )
    for name in ("zip-worker", "browser-autotest", "nginx"):
        assert "secrets" not in services[name]
        assert "backup_secret_data:/run/backup-secret:ro" not in services[name].get("volumes", [])
    assert services["zip-volume-init"]["image"].startswith("ba/app:${IMAGE_TAG:?")
    assert services["browser-autotest"]["image"].startswith("ba/app:${IMAGE_TAG:?")
    assert set(services["zip-worker"]) == {"image"}
    assert services["zip-worker"]["image"].startswith("ba/app:${IMAGE_TAG:?")
    assert services["browser-autotest"]["environment"]["BROWSER_AUTOTEST_INSECURE_TLS"] == "false"
    assert services["nginx"]["image"].startswith("nginxinc/nginx-unprivileged:1.29-alpine@sha256:")
    assert services["db"]["image"].startswith("postgres:18@sha256:")
    assert services["nginx"]["networks"] == ["edge", "proxy", "autotestnet"]
    assert services["web"]["networks"]["proxy"]["aliases"] == ["web-proxy"]
    assert services["nginx"]["ports"] == [
        "${PROD_BIND_IP:?PROD_BIND_IP is required}:${PROD_HTTP_PORT:-80}:8080",
        "${PROD_BIND_IP:?PROD_BIND_IP is required}:${PROD_HTTPS_PORT:-443}:8443",
    ]
    assert prod["networks"]["proxy"]["internal"] is True
    assert (
        prod["networks"]["proxy"]["ipam"]["config"][0]["subnet"]
        == "${PROXY_SUBNET:?PROXY_SUBNET is required}"
    )
    assert "latest" not in str(prod)


def test_database_health_requires_tcp_after_first_boot() -> None:
    # The image opens a temporary Unix socket while running initialization SQL.
    check = _load("compose.yml")["services"]["db"]["healthcheck"]["test"]
    assert "pg_isready -h 127.0.0.1" in " ".join(check)
    ci_db = _load(".github/workflows/ci.yml")["jobs"]["quality"]["services"]["db"]
    assert "pg_isready -h 127.0.0.1" in ci_db["options"]


def test_secret_bearing_services_pin_backup_runtime_role() -> None:
    services = _load("compose.yml")["services"]

    assert services["web"]["environment"]["BA_RUNTIME_ROLE"] == "web"
    assert services["worker"]["environment"]["BA_RUNTIME_ROLE"] == "worker"
    assert services["beat"]["environment"]["BA_RUNTIME_ROLE"] == "beat"
    assert services["backup"]["environment"]["BA_RUNTIME_ROLE"] == "backup"
    assert services["restore-check"]["environment"]["BA_RUNTIME_ROLE"] == "restore-check"


def test_zip_worker_declares_secretless_runtime_role() -> None:
    base = _load("compose.yml")
    environment = base["services"]["zip-worker"]["environment"]

    assert environment["BA_RUNTIME_ROLE"] == "zip-worker"
    assert (
        environment["DJANGO_SETTINGS_MODULE"] == "${DJANGO_SETTINGS_MODULE:-config.settings.prod}"
    )
    assert not any(name.startswith(("BACKUP_", "S3_")) for name in environment)


def test_production_env_template_has_no_secrets_and_warns() -> None:
    text = (ROOT / ".env.production.example").read_text(encoding="utf-8")
    assert "TEMPLATE ONLY" in text
    for secret in (
        "DJANGO_SECRET_KEY",
        "POSTGRES_PASSWORD",
        "EMAIL_PASSWORD",
        "NICKNAME_HMAC_KEY",
        "BACKUP_PASSPHRASE",
        "BACKUP_PASSPHRASE_HOST_FILE",
        "BACKUP_PASSPHRASE_FILE",
        "S3_SECRET_KEY",
    ):
        lines = [line for line in text.splitlines() if line.startswith(f"{secret}=")]
        assert lines == [f"{secret}="], secret
    for required in (
        "PROD_DOMAIN",
        "GAMES_DOMAIN",
        "TLS_CERT_DIR",
        "PROXY_SUBNET",
        "TRUSTED_PROXY_IPS",
        "TERMS_VERSION",
        "PRIVACY_VERSION",
        "BA_BACKUP_CHECK_ENABLED",
        "BACKUP_ENCRYPTION_REQUIRED",
        "BACKUP_UPLOAD_REQUIRED",
        "BACKUP_REQUIRE_RESTORE_VERIFICATION",
        "BACKUP_TARGET_URI",
        "BACKUP_KEY_ID",
    ):
        assert required in text


_TEMPLATE_SECRET_KEYS = frozenset(
    {
        "DJANGO_SECRET_KEY",
        "POSTGRES_PASSWORD",
        "EMAIL_PASSWORD",
        "NICKNAME_HMAC_KEY",
        "BACKUP_PASSPHRASE",
        "BACKUP_PASSPHRASE_HOST_FILE",
        "BACKUP_PASSPHRASE_FILE",
        "S3_SECRET_KEY",
    }
)


def _template_secret_violations(text: str) -> list[str]:
    violations: list[str] = []
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if (
            separator
            and key in _TEMPLATE_SECRET_KEYS
            and value
            and not (value.startswith("<") and value.endswith(">"))
        ):
            violations.append(key)
    return violations


def test_production_env_template_browser_flags_and_secret_guard() -> None:
    text = (ROOT / ".env.production.example").read_text(encoding="utf-8")

    for line in (
        "BROWSER_AUTOTEST_ENABLED=True",
        "PUBLISH_REQUIRE_BROWSER_AUTOTEST=True",
        "BROWSER_AUTOTEST_INSECURE_TLS=False",
        "BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS=604800",
    ):
        assert line in text
    assert _template_secret_violations(text) == []

    bad = text.replace("DJANGO_SECRET_KEY=\n", "DJANGO_SECRET_KEY=real-production-secret\n", 1)
    assert bad != text
    assert "DJANGO_SECRET_KEY" in _template_secret_violations(bad)


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_compose_config_mounts_file_passphrase_as_secret(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_value = "file-mode-synthetic-passphrase"
    secret_file.write_text(secret_value + "\n", encoding="utf-8")
    secret_file.chmod(0o600)
    env_file = _write_env(
        tmp_path,
        certs,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    project = tmp_path / "project"
    project.mkdir()
    env = dict(os.environ)
    env.update({"PROD_ENV_FILE": str(env_file), "IMAGE_TAG": f"sha-{PRODUCT_SHA}"})
    result = subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "breaktime-arcade-prod",
            "--profile",
            "beat",
            "--profile",
            "backup",
            "--profile",
            "restore-check",
            "--profile",
            "backup-secret-init",
            "--project-directory",
            str(project),
            "-f",
            str(ROOT / "compose.yml"),
            "-f",
            str(ROOT / "compose.prod.yml"),
            "--env-file",
            str(env_file),
            "config",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["secrets"]["backup_passphrase"]["file"] == str(secret_file)
    assert data["services"]["backup-secret-init"]["secrets"] == [
        {"source": "backup_passphrase", "target": "/run/secrets/backup_passphrase"}
    ]
    for name in ("web", "worker", "beat", "backup", "restore-check"):
        assert "secrets" not in data["services"][name]
        assert data["services"][name]["environment"]["BACKUP_PASSPHRASE_FILE"] == (
            "/run/backup-secret/backup_passphrase"
        )
        assert any(
            mount["type"] == "volume"
            and mount["target"] == "/run/backup-secret"
            and mount.get("read_only") is True
            for mount in data["services"][name]["volumes"]
        )
    assert secret_value not in result.stdout
    assert secret_value not in result.stderr
    for name in ("zip-worker", "browser-autotest", "nginx"):
        service = data["services"][name]
        assert "secrets" not in service
        assert all(mount["target"] != "/run/backup-secret" for mount in service.get("volumes", []))


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_real_compose_normal_startup_excludes_secret_init(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    env_file = _write_env(tmp_path, certs)
    project = tmp_path / "project"
    project.mkdir()
    secret_dir = project / "infra/backup-secrets"
    secret_dir.mkdir(parents=True)
    (secret_dir / "empty").write_bytes(b"")
    env = dict(os.environ)
    env.update({"PROD_ENV_FILE": str(env_file), "IMAGE_TAG": f"sha-{PRODUCT_SHA}"})
    common = [
        "docker",
        "compose",
        "-p",
        "breaktime-arcade-prod",
        "--project-directory",
        str(project),
        "-f",
        str(ROOT / "compose.yml"),
        "-f",
        str(ROOT / "compose.prod.yml"),
        "--env-file",
        str(env_file),
    ]
    normal = subprocess.run(
        common + ["--profile", "beat", "config", "--services"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert normal.returncode == 0, normal.stderr
    assert "backup-secret-init" not in normal.stdout.splitlines()
    assert "web" in normal.stdout.splitlines()
    explicit = subprocess.run(
        common + ["--profile", "beat", "--profile", "backup-secret-init", "config", "--services"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert explicit.returncode == 0, explicit.stderr
    assert "backup-secret-init" in explicit.stdout.splitlines()


def test_gitignore_covers_production_artifacts() -> None:
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "!.env.production.example" in text
    assert "infra/nginx/prod.conf" in text
    assert "infra/backup-secrets/*" in text
    assert "!infra/backup-secrets/empty" in text


# --- Docker-backed compose/nginx checks ------------------------------------


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_compose_config_does_not_inherit_dev_env(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    env_file = _write_env(tmp_path, certs, PROD_SENTINEL="prod")
    project = tmp_path / "project"
    project.mkdir()
    secret_dir = project / "infra/backup-secrets"
    secret_dir.mkdir(parents=True)
    (secret_dir / "empty").write_bytes(b"")
    (project / ".env").write_text(
        "DEV_SENTINEL=dev\nUV_VERSION=0.9.0\nPOSTGRES_DB=ba\nPOSTGRES_USER=ba\nPOSTGRES_PASSWORD=ba\n",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env.update({"PROD_ENV_FILE": str(env_file), "IMAGE_TAG": f"sha-{PRODUCT_SHA}"})
    command = [
        "docker",
        "compose",
        "--profile",
        "beat",
        "--profile",
        "backup",
        "--profile",
        "restore-check",
        "--profile",
        "backup-secret-init",
        "--project-directory",
        str(project),
        "-f",
        str(ROOT / "compose.yml"),
        "-f",
        str(ROOT / "compose.prod.yml"),
        "--env-file",
        str(env_file),
        "config",
        "--format",
        "json",
    ]
    result = subprocess.run(command, capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["name"] == "breaktime-arcade-prod"
    assert data["secrets"]["backup_passphrase"]["file"].endswith("infra/backup-secrets/empty")
    assert data["services"]["backup-secret-init"]["secrets"] == [
        {"source": "backup_passphrase", "target": "/run/secrets/backup_passphrase"}
    ]
    for name in ("web", "worker", "beat", "backup", "restore-check"):
        service = data["services"][name]
        environment = service["environment"]
        assert environment["PROD_SENTINEL"] == "prod"
        assert environment["SENTRY_RELEASE"] == f"sha-{PRODUCT_SHA}"
        assert "DEV_SENTINEL" not in environment
        assert environment["RUN_MIGRATIONS"] == "0"
        assert environment["DJANGO_SETTINGS_MODULE"] == "config.settings.prod"
        assert environment["BACKUP_PASSPHRASE_HOST_FILE"] == ""
        assert environment["BACKUP_PASSPHRASE_FILE"] == ""
        assert service["image"] == f"ba/app:sha-{PRODUCT_SHA}"
        assert "secrets" not in service
        assert any(
            mount["type"] == "volume"
            and mount["target"] == "/run/backup-secret"
            and mount.get("read_only") is True
            for mount in service["volumes"]
        )
    for name in ("zip-worker", "browser-autotest", "nginx"):
        assert "secrets" not in data["services"][name]
        assert all(
            mount["target"] != "/run/backup-secret"
            for mount in data["services"][name].get("volumes", [])
        )
    assert "PROD_SENTINEL" not in data["services"]["zip-worker"].get("environment", {})
    assert "PROD_SENTINEL" not in data["services"]["browser-autotest"].get("environment", {})
    for name in (
        "db",
        "redis-cache",
        "redis-broker",
        "redis-zip",
        "redis-throttle",
        "web",
        "worker",
        "beat",
        "zip-worker",
        "browser-autotest",
        "backup",
        "restore-check",
    ):
        assert not data["services"][name].get("ports"), name
    gateway = data["services"]["autotest-gateway"]
    assert not gateway.get("ports") and not gateway.get("profiles")
    assert set(gateway["networks"]) == {"autotestnet"}
    assert data["networks"]["autotestnet"]["internal"]
    assert gateway["read_only"] is True
    assert set(gateway["environment"]) == {
        "GATE_PORTAL",
        "GATE_PREVIEW",
        "GATE_PORTAL_CERT",
        "GATE_PORTAL_KEY",
        "GATE_GAMES_CERT",
        "GATE_GAMES_KEY",
    }
    assert gateway["environment"]["GATE_PREVIEW"] == f"preview.{GAMES_DOMAIN}"
    runner = data["services"]["browser-autotest"]
    assert runner["environment"]["BROWSER_AUTOTEST_RESOLVER"] == "autotest-gateway:9443"
    assert "BROWSER_AUTOTEST_CERT_SPKI" not in runner["environment"]
    assert runner["depends_on"]["autotest-gateway"]["condition"] == "service_healthy"
    nginx_ports = data["services"]["nginx"]["ports"]
    assert {str(port["target"]) for port in nginx_ports} == {"8080", "8443"}
    assert {str(port["published"]) for port in nginx_ports} == {HTTP_PORT, HTTPS_PORT}
    assert set(data["services"]["nginx"]["networks"]) == {"edge", "proxy", "autotestnet"}
    assert data["services"]["web"]["networks"]["proxy"]["aliases"] == ["web-proxy"]
    assert "mailpit" not in data["services"]
    assert "X-Forwarded-Proto" in data["services"]["web"]["healthcheck"]["test"][1]


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_nginx_template_passes_nginx_t(tmp_path: Path) -> None:
    if shutil.which("openssl") is None:
        pytest.skip("openssl is required")
    certs = _certs(tmp_path)
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    rendered = _renderer().render(template, RENDER_ENV)
    config = tmp_path / "prod.conf"
    config.write_text(rendered, encoding="utf-8")
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--add-host",
            "web-proxy:127.0.0.1",
            "-v",
            f"{config}:/etc/nginx/nginx.conf:ro",
            "-v",
            f"{certs}:/etc/nginx/certs:ro",
            "--entrypoint",
            "nginx",
            "nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6",
            "-t",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_live_nginx_rejects_unknown_host_and_separates_routes(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    config = tmp_path / "prod.conf"
    config.write_text(_renderer().render(template, RENDER_ENV), encoding="utf-8")

    def free_port() -> int:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    http_port = free_port()
    https_port = free_port()
    while https_port == http_port:
        https_port = free_port()
    name = f"ba-prod-route-{uuid.uuid4().hex[:10]}"
    image = (
        "nginxinc/nginx-unprivileged:1.29-alpine@sha256:"
        "0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
    )
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            name,
            "--add-host",
            "web-proxy:127.0.0.1",
            "-p",
            f"127.0.0.1:{http_port}:8080",
            "-p",
            f"127.0.0.1:{https_port}:8443",
            "-v",
            f"{config}:/etc/nginx/nginx.conf:ro",
            "-v",
            f"{certs}:/etc/nginx/certs:ro",
            image,
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    def curl(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["curl", "-sS", "--max-time", "5", *args],
            capture_output=True,
            text=True,
        )

    try:
        portal = PROD_DOMAIN
        games = f"smoke.{GAMES_DOMAIN}"
        portal_http = None
        for _ in range(50):
            portal_http = curl(
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "--resolve",
                f"{portal}:{http_port}:127.0.0.1",
                f"http://{portal}:{http_port}/",
            )
            if portal_http.stdout == "308":
                break
            time.sleep(0.1)
        else:
            details = portal_http.stderr or portal_http.stdout if portal_http else "no response"
            pytest.fail(f"nginx test container did not answer HTTP: {details}")
        assert portal_http.stdout == "308"

        unknown_http = curl(
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            "--resolve",
            f"unknown.invalid:{http_port}:127.0.0.1",
            f"http://unknown.invalid:{http_port}/",
        )
        assert unknown_http.returncode != 0 or unknown_http.stdout in {"000", "444"}

        portal_https = curl(
            "-k",
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            "--resolve",
            f"{portal}:{https_port}:127.0.0.1",
            f"https://{portal}:{https_port}/healthz",
        )
        assert portal_https.stdout in {"502", "503"}

        headers = tmp_path / "games.headers"
        games_https = curl(
            "-k",
            "-D",
            str(headers),
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            "--resolve",
            f"{games}:{https_port}:127.0.0.1",
            f"https://{games}:{https_port}/",
        )
        assert games_https.stdout == "404"
        header_text = headers.read_text(encoding="utf-8").lower()
        assert "content-security-policy" in header_text
        assert "frame-ancestors" in header_text
        assert "x-robots-tag: noindex" in header_text
        assert "strict-transport-security" in header_text

        unknown_https = curl(
            "-k",
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            "--resolve",
            f"unknown.invalid:{https_port}:127.0.0.1",
            f"https://unknown.invalid:{https_port}/",
        )
        assert unknown_https.returncode != 0 or unknown_https.stdout in {"000", "444"}
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True, text=True)


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_live_nginx_blocks_metrics_on_both_portal_listeners(tmp_path: Path) -> None:
    """Public portal listeners return 404 for metrics; the web backend is never hit."""
    certs = _certs(tmp_path)
    http_port = _free_tcp_port()
    https_port = _free_tcp_port()
    while https_port == http_port:
        https_port = _free_tcp_port()
    render_env = {
        **RENDER_ENV,
        "PROD_HTTPS_PORT": str(https_port),
        "PORTAL_ORIGIN": f"https://{PROD_DOMAIN}:{https_port}",
    }
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    config = tmp_path / "prod.conf"
    config.write_text(_renderer().render(template, render_env), encoding="utf-8")
    backend_conf = tmp_path / "backend.conf"
    backend_conf.write_text(
        "worker_processes 1; pid /tmp/nginx.pid; "
        "events { worker_connections 64; } "
        "http { access_log /tmp/access.log; "
        "server { listen 8000; location / { return 200 'backend-ok'; } } }\n",
        encoding="utf-8",
    )
    image = (
        "nginxinc/nginx-unprivileged:1.29-alpine@sha256:"
        "0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
    )
    network = f"ba-metrics-guard-{uuid.uuid4().hex[:8]}"
    backend = f"{network}-backend"
    frontend = f"{network}-frontend"
    subprocess.run(["docker", "network", "create", network], check=True, capture_output=True)
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                backend,
                "--network",
                network,
                "--network-alias",
                "web-proxy",
                "-v",
                f"{backend_conf}:/etc/nginx/nginx.conf:ro",
                image,
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                frontend,
                "--network",
                network,
                "-p",
                f"127.0.0.1:{http_port}:8080",
                "-p",
                f"127.0.0.1:{https_port}:8443",
                "-v",
                f"{config}:/etc/nginx/nginx.conf:ro",
                "-v",
                f"{certs}:/etc/nginx/certs:ro",
                image,
            ],
            check=True,
            capture_output=True,
        )

        def curl(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                ["curl", "--path-as-is", "-sS", "--max-time", "5", *args],
                capture_output=True,
                text=True,
            )

        def status(url: str, port: int, *, scheme: str = "https") -> str:
            extra = ["-k"] if scheme == "https" else []
            result = curl(
                *extra,
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "--resolve",
                f"{PROD_DOMAIN}:{port}:127.0.0.1",
                f"{scheme}://{PROD_DOMAIN}:{port}{url}",
            )
            return result.stdout.strip()

        redirect = ""
        for _ in range(50):
            result = curl(
                "-o",
                "/dev/null",
                "-w",
                "%{redirect_url}",
                "--resolve",
                f"{PROD_DOMAIN}:{http_port}:127.0.0.1",
                f"http://{PROD_DOMAIN}:{http_port}/healthz",
            )
            redirect = result.stdout.strip()
            if redirect:
                break
            time.sleep(0.1)
        assert redirect == f"https://{PROD_DOMAIN}:{https_port}/healthz"

        body = ""
        for _ in range(50):
            result = curl(
                "-k",
                "--resolve",
                f"{PROD_DOMAIN}:{https_port}:127.0.0.1",
                f"https://{PROD_DOMAIN}:{https_port}/healthz",
            )
            body = result.stdout.strip()
            if body == "backend-ok":
                break
            time.sleep(0.2)
        assert body == "backend-ok"

        # Both portal listeners, exact path and subpaths: Nginx returns 404.
        assert status("/internal/metrics?probe=1", http_port, scheme="http") == "404"
        assert status("/internal/metrics/child", http_port, scheme="http") == "404"
        assert status("/internal/metrics?probe=1", https_port) == "404"
        assert status("/internal/metrics/child", https_port) == "404"
        assert status("/internal/%6detrics", https_port) == "404"
        assert status("/internal/metrics%2Fchild", https_port) == "404"
        assert status("/internal/metrics%2fchild", https_port) == "404"
        assert status("/Internal/Metrics", https_port) == "404"
        assert status("//internal//metrics", https_port) == "404"
        assert status("/internal/./metrics", https_port) == "404"

        # Ordinary portal traffic is unchanged.
        assert status("/healthz", http_port, scheme="http") == "308"
        assert status("/healthz", https_port) == "200"

        # Unknown hosts stay closed; game hosts never reach the Django proxy.
        for port, scheme in ((http_port, "http"), (https_port, "https")):
            extra = ["-k"] if scheme == "https" else []
            unknown = curl(
                *extra,
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "--resolve",
                f"unknown.invalid:{port}:127.0.0.1",
                f"{scheme}://unknown.invalid:{port}/",
            )
            assert unknown.returncode != 0 or unknown.stdout.strip() in {"000", "444"}
        game = f"smoke.{GAMES_DOMAIN}"
        game_metrics = curl(
            "-k",
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            "--resolve",
            f"{game}:{https_port}:127.0.0.1",
            f"https://{game}:{https_port}/internal/metrics",
        )
        assert game_metrics.stdout.strip() == "404"

        # The upstream web backend saw normal traffic and no metrics request.
        access = subprocess.run(
            ["docker", "exec", backend, "cat", "/tmp/access.log"],
            capture_output=True,
            text=True,
        )
        assert access.returncode == 0, access.stderr
        assert "/healthz" in access.stdout
        assert "/internal/metrics" not in access.stdout
    finally:
        subprocess.run(["docker", "rm", "-f", frontend], capture_output=True)
        subprocess.run(["docker", "rm", "-f", backend], capture_output=True)
        subprocess.run(["docker", "network", "rm", network], capture_output=True)


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
def test_live_nginx_reresolves_recreated_web_container(tmp_path: Path) -> None:
    """A release/rollback recreates web; nginx must not keep the old IP."""
    certs = _certs(tmp_path)
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    rendered = _renderer().render(template, RENDER_ENV).replace("valid=30s", "valid=2s")
    assert "valid=2s" in rendered
    config = tmp_path / "prod.conf"
    config.write_text(rendered, encoding="utf-8")

    def backend_config(name: str) -> Path:
        path = tmp_path / f"backend-{name}.conf"
        path.write_text(
            "worker_processes 1; pid /tmp/nginx.pid; "
            "events { worker_connections 64; } "
            "http { server { listen 8000; location / { "
            f"return 200 '{name}'; }} }} }}\n",
            encoding="utf-8",
        )
        return path

    image = (
        "nginxinc/nginx-unprivileged:1.29-alpine@sha256:"
        "0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
    )
    network = f"ba-reresolve-{uuid.uuid4().hex[:8]}"
    backend = f"{network}-backend"
    frontend = f"{network}-frontend"
    https_port = _free_tcp_port()
    subprocess.run(["docker", "network", "create", network], check=True, capture_output=True)
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                backend,
                "--network",
                network,
                "--network-alias",
                "web-proxy",
                "-v",
                f"{backend_config('backend-a')}:/etc/nginx/nginx.conf:ro",
                image,
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                frontend,
                "--network",
                network,
                "-p",
                f"127.0.0.1:{https_port}:8443",
                "-v",
                f"{config}:/etc/nginx/nginx.conf:ro",
                "-v",
                f"{certs}:/etc/nginx/certs:ro",
                image,
            ],
            check=True,
            capture_output=True,
        )

        def body() -> str:
            result = subprocess.run(
                [
                    "curl",
                    "-k",
                    "-sS",
                    "--max-time",
                    "5",
                    "--resolve",
                    f"{PROD_DOMAIN}:{https_port}:127.0.0.1",
                    f"https://{PROD_DOMAIN}:{https_port}/healthz",
                ],
                capture_output=True,
                text=True,
            )
            return result.stdout.strip()

        first = ""
        for _ in range(50):
            first = body()
            if first == "backend-a":
                break
            time.sleep(0.2)
        assert first == "backend-a"

        subprocess.run(["docker", "rm", "-f", backend], check=True, capture_output=True)
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                backend,
                "--network",
                network,
                "--network-alias",
                "web-proxy",
                "-v",
                f"{backend_config('backend-b')}:/etc/nginx/nginx.conf:ro",
                image,
            ],
            check=True,
            capture_output=True,
        )
        second = ""
        for _ in range(50):
            time.sleep(0.2)
            second = body()
            if second == "backend-b":
                break
        assert second == "backend-b"
    finally:
        subprocess.run(["docker", "rm", "-f", frontend], capture_output=True)
        subprocess.run(["docker", "rm", "-f", backend], capture_output=True)
        subprocess.run(["docker", "network", "rm", network], capture_output=True)


# --- Production runtime gate (mock upstream + live nginx) -------------------


RUNTIME_HASH = "d" * 64
OTHER_RUNTIME_HASH = "e" * 64
PRIVATE_TOKEN = "SECRETTOKEN123"
NGINX_IMAGE = (
    "nginxinc/nginx-unprivileged:1.29-alpine@sha256:"
    "0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
)


def _mock_gate_config() -> str:
    return f"""\
worker_processes 1;
pid /tmp/nginx.pid;
events {{ worker_connections 64; }}
http {{
    access_log off;
    server {{
        listen 8000;
        location = /internal/runtime-gate {{
            if ($http_x_internal_runtime_gate != "1") {{ return 403; }}
            if ($http_x_forwarded_proto != "https") {{ return 403; }}
            if ($http_x_original_uri !~ "^/v/{RUNTIME_HASH}(/|$)") {{ return 403; }}
            if ($http_x_original_uri ~* "(^|/)(\\.\\.|%2e%2e|\\.%2e|%2e\\.)(/|$)") {{ return 403; }}
            if ($http_x_original_uri ~* "%2f|%5c") {{ return 403; }}
            if ($http_x_original_uri ~* "forbidden") {{ return 403; }}
            if ($http_x_original_uri ~* "notfound") {{ return 404; }}
            if ($http_x_original_uri ~* "failgate") {{ return 500; }}
            return 204;
        }}
        location / {{ return 404; }}
    }}
}}
"""


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker is required")
@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl is required")
def test_production_runtime_gate_and_private_paths(tmp_path: Path) -> None:
    """Prove the production gate contract with a real nginx and mock upstream."""
    certs = _certs(tmp_path)
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    config = tmp_path / "prod.conf"
    config.write_text(_renderer().render(template, RENDER_ENV), encoding="utf-8")
    config.chmod(0o644)

    runtime = tmp_path / "runtime"
    for label, runtime_hash, body in (
        ("smoke", RUNTIME_HASH, "current-runtime"),
        ("smoke", OTHER_RUNTIME_HASH, "other-runtime"),
    ):
        directory = runtime / label / runtime_hash
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "index.html").write_text(body, encoding="utf-8")
        directory.chmod(0o755)
        (directory / "index.html").chmod(0o644)
    (runtime / "smoke" / RUNTIME_HASH / "assets").mkdir()
    (runtime / "smoke" / RUNTIME_HASH / "assets" / "draft-runtime.png").write_text(
        "legitimate-asset", encoding="utf-8"
    )
    runtime.chmod(0o755)

    mock_config = tmp_path / "mock.conf"
    mock_config.write_text(_mock_gate_config(), encoding="utf-8")
    mock_config.chmod(0o644)

    network = f"ba-prod-gate-{uuid.uuid4().hex[:10]}"
    mock_name = f"{network}-mock"
    front_name = f"{network}-front"
    https_port = _free_tcp_port()
    subprocess.run(["docker", "network", "create", network], check=True, capture_output=True)
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                mock_name,
                "--network",
                network,
                "--network-alias",
                "web-proxy",
                "-v",
                f"{mock_config}:/etc/nginx/nginx.conf:ro",
                NGINX_IMAGE,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                front_name,
                "--network",
                network,
                "-p",
                f"127.0.0.1:{https_port}:8443",
                "-v",
                f"{config}:/etc/nginx/nginx.conf:ro",
                "-v",
                f"{certs}:/etc/nginx/certs:ro",
                "-v",
                f"{runtime}:/app/runtime:ro",
                NGINX_IMAGE,
            ],
            check=True,
            capture_output=True,
            text=True,
        )

        def fetch(
            path: str,
            *,
            host: str = f"smoke.{GAMES_DOMAIN}",
            path_as_is: bool = False,
            headers: tuple[str, ...] = (),
        ) -> tuple[str, str]:
            body_path = tmp_path / "body.out"
            body_path.unlink(missing_ok=True)
            args = ["curl", "-k", "-sS", "--max-time", "5"]
            if path_as_is:
                args.append("--path-as-is")
            for header in headers:
                args.extend(["-H", header])
            args.extend(
                [
                    "--resolve",
                    f"{host}:{https_port}:127.0.0.1",
                    "-o",
                    str(body_path),
                    "-w",
                    "%{http_code}",
                ]
            )
            url = f"https://{host}:{https_port}{path}"
            result = subprocess.run([*args, url], capture_output=True, text=True)
            body = body_path.read_text(encoding="utf-8") if body_path.exists() else ""
            return result.stdout.strip(), body

        ready = ""
        for _ in range(50):
            ready, _body = fetch("/")
            if ready not in {"", "000"}:
                break
            time.sleep(0.1)
        else:
            pytest.fail(f"production nginx did not answer: {ready}")

        allowed = f"/v/{RUNTIME_HASH}/index.html"
        code, body = fetch(allowed)
        assert (code, body) == ("200", "current-runtime")

        # Client-supplied internal/original headers must be overwritten by the
        # proxy subrequest; a spoof attempt cannot change the gate decision.
        spoofed = f"/v/{OTHER_RUNTIME_HASH}/index.html"
        code, body = fetch(
            allowed,
            headers=(
                "X-Internal-Runtime-Gate: 0",
                "X-Original-Host: evil.invalid",
                f"X-Original-URI: {spoofed}",
            ),
        )
        assert (code, body) == ("200", "current-runtime")

        other = f"/v/{OTHER_RUNTIME_HASH}/index.html"
        code, body = fetch(other)
        assert code == "403"
        assert "other-runtime" not in body

        # auth_request propagates 401/403; a 404/500 from the gate is converted
        # to 500 by nginx. All are fail-closed and serve no runtime file.
        for marker, expected in (
            ("forbidden", {"403"}),
            ("notfound", {"404", "500"}),
            ("failgate", {"500"}),
        ):
            code, body = fetch(f"/v/{RUNTIME_HASH}/{marker}/index.html")
            assert code in expected, (marker, code, body)
            assert "current-runtime" not in body

        short = f"/v/{RUNTIME_HASH[:12]}/index.html"
        code, body = fetch(short)
        assert code == "404"
        assert "current-runtime" not in body

        upper = f"/v/{RUNTIME_HASH.upper()}/index.html"
        code, body = fetch(upper)
        assert code == "404"
        assert "current-runtime" not in body

        traversal_paths = (
            f"/v/{RUNTIME_HASH}/../{OTHER_RUNTIME_HASH}/index.html",
            f"/v/{RUNTIME_HASH}/%2e%2e/{OTHER_RUNTIME_HASH}/index.html",
            f"/v/{RUNTIME_HASH}/%2E%2e/{OTHER_RUNTIME_HASH}/index.html",
            f"/v/{RUNTIME_HASH}/%2f{OTHER_RUNTIME_HASH}/index.html",
            f"/v/{RUNTIME_HASH}/%5c{OTHER_RUNTIME_HASH}/index.html",
            f"/v/{RUNTIME_HASH}\\..\\{OTHER_RUNTIME_HASH}/index.html",
        )
        for path in traversal_paths:
            code, body = fetch(path, path_as_is=True)
            assert code != "200", (path, code, body)
            assert "other-runtime" not in body
            assert "current-runtime" not in body

        private = f"/candidate-runtime/{uuid.uuid4()}/{PRIVATE_TOKEN}/index.html"
        draft = f"/draft-runtime/{PRIVATE_TOKEN}/index.html"
        for host in (PROD_DOMAIN, f"smoke.{GAMES_DOMAIN}"):
            for path in (
                private,
                draft,
                private.replace("candidate", "Candidate"),
                draft.replace("draft", "Draft"),
            ):
                code, body = fetch(path, host=host)
                assert code == "404"
                assert PRIVATE_TOKEN not in body

        # Percent-encoded slash/dot prefixes must also hit the deny/redaction
        # path, not the portal proxy or the game 404 catch-all.
        for path in (
            f"/%2fcandidate-runtime/{uuid.uuid4()}/{PRIVATE_TOKEN}/index.html",
            f"/x/%2fcandidate-runtime/{uuid.uuid4()}/{PRIVATE_TOKEN}/index.html",
        ):
            for host in (PROD_DOMAIN, f"smoke.{GAMES_DOMAIN}"):
                code, body = fetch(path, host=host, path_as_is=True)
                assert code == "404"
                assert PRIVATE_TOKEN not in body

        missing = f"/v/{RUNTIME_HASH}/missing-asset.js"
        code, body = fetch(missing)
        assert code == "404"
        assert "current-runtime" not in body

        # A legitimate bundle path containing "draft-runtime" as a filename
        # must not be blocked by the private-path deny locations.
        code, body = fetch(f"/v/{RUNTIME_HASH}/assets/draft-runtime.png")
        assert (code, body) == ("200", "legitimate-asset")

        for path in ("/_runtime_gate", "/internal/runtime-gate"):
            for host in (PROD_DOMAIN, f"smoke.{GAMES_DOMAIN}"):
                code, body = fetch(path, host=host)
                assert code == "404"
                assert "current-runtime" not in body
        code, body = fetch(
            "/_runtime_gate",
            host=f"smoke.{GAMES_DOMAIN}",
            headers=("X-Internal-Runtime-Gate: 1",),
        )
        assert code == "404"
        assert "current-runtime" not in body

        # A normal portal path containing the substring must still be proxied
        # (ba_json), not caught by the private-path deny.
        code, body = fetch("/games/draft-runtime-battle/", host=PROD_DOMAIN)
        assert code == "404"
        assert "current-runtime" not in body

        unknown_code, unknown_body = fetch(allowed, host="unknown.invalid", path_as_is=True)
        assert unknown_code in {"", "000", "444"}
        assert "current-runtime" not in unknown_body

        logs = subprocess.run(
            ["docker", "logs", front_name],
            capture_output=True,
            text=True,
        ).stdout
        access_lines = [line for line in logs.splitlines() if line.startswith('{"time"')]
        assert access_lines
        assert any('"uri":"[redacted]"' in line for line in access_lines)
        assert all(PRIVATE_TOKEN not in line for line in access_lines)
        assert all(RUNTIME_HASH not in line for line in access_lines)
        assert all('"request_id":""' not in line for line in access_lines)
        assert any('"uri":"/games/draft-runtime-battle/"' in line for line in access_lines)

        subprocess.run(["docker", "stop", mock_name], check=True, capture_output=True)
        code, body = fetch(allowed)
        # An unavailable auth upstream may yield nginx 5xx or a closed
        # connection (curl 000); either way no runtime file is served.
        assert code in {"", "000", "500", "502", "503", "504"}
        assert "current-runtime" not in body
    finally:
        subprocess.run(["docker", "stop", front_name, mock_name], capture_output=True)
        subprocess.run(["docker", "network", "rm", network], capture_output=True)


def test_production_nginx_runtime_gate_contract() -> None:
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    rendered = _renderer().render(template, RENDER_ENV)

    assert 'location ~ "^/v/(?<vhash>[0-9a-f]{64})/(?<vpath>.+)$" {' in rendered
    assert "12,64" not in rendered
    assert rendered.count("auth_request /_runtime_gate;") == 1
    assert "location = /_runtime_gate {" in rendered
    assert "internal;" in rendered
    assert "access_log off;" in rendered
    assert "proxy_pass http://django/internal/runtime-gate;" in rendered
    assert 'proxy_set_header X-Internal-Runtime-Gate "1";' in rendered
    assert rendered.count("proxy_set_header X-Forwarded-Proto https;") >= 2
    assert "proxy_set_header X-Original-Host $host;" in rendered
    assert "proxy_set_header X-Original-URI $request_uri;" in rendered
    assert "proxy_set_header X-Request-ID $request_id;" in rendered
    assert "log_format ba_runtime" in rendered
    assert '"uri":"[redacted]"' in rendered
    assert "error_log /dev/stderr error;" in rendered
    assert "access_log /dev/stdout ba_runtime;" in rendered
    assert "location ^~ /internal/ {" in rendered
    assert "location ^~ /candidate-runtime/" in rendered
    assert "location ^~ /draft-runtime/" in rendered
    assert "location ~* /(candidate|draft)-runtime(?:/|$) {" in rendered
    assert "try_files /$game_label/$vhash/$vpath =404;" in rendered


# --- Renderer / routing ----------------------------------------------------


def test_nginx_renderer_allowlist_and_routing() -> None:
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")
    rendered = _renderer().render(template, RENDER_ENV)

    assert "${" not in rendered
    for native in (
        "$host",
        "$request_id",
        "$remote_addr",
        "$request_time",
        "$upstream_addr",
        "$game_cache",
        "$game_label",
        "$vhash",
        "$vpath",
    ):
        assert native in rendered
    assert "resolver 127.0.0.11" in rendered
    assert "server web-proxy:8000 resolve;" in rendered
    assert "listen 8080 default_server;" in rendered
    assert "listen 8443 ssl default_server;" in rendered
    assert rendered.count("return 444;") >= 2
    assert f"server_name {PROD_DOMAIN};" in rendered
    assert "${GAMES_DOMAIN_REGEX}" not in rendered
    assert re.escape(GAMES_DOMAIN) in rendered
    assert f"frame-ancestors https://{PROD_DOMAIN}:{HTTPS_PORT};" in rendered
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in rendered
    assert "$proxy_add_x_forwarded_for" not in rendered
    assert "alias /app/staticfiles/;" in rendered
    assert "alias /app/media/;" in rendered
    assert "root /app/runtime;" in rendered
    assert "server_tokens off;" in rendered
    # HSTS for game subdomains is nginx-only; portal HSTS remains in prod.py.
    assert rendered.count("Strict-Transport-Security") >= 2
    assert '"uri":"$ba_log_uri"' in rendered
    assert '"uri":"$uri"' not in rendered
    assert '~*/auth/ "[redacted]";' in rendered
    code = "\n".join(line for line in rendered.splitlines() if not line.lstrip().startswith("#"))
    assert "$args" not in code
    assert "portal.test" not in rendered and "games.test" not in rendered
    assert rendered.count("listen 8080;") == 2
    assert rendered.count("listen 8443 ssl;") == 2
    # Both portal listeners (HTTP redirect and HTTPS proxy) must block the
    # internal metrics endpoint themselves; subpaths must not fall through.
    assert rendered.count("location = /internal/metrics { return 404; }") == 2
    assert rendered.count("location ^~ /internal/metrics/ { return 404; }") == 2
    assert rendered.count("location ~* ^/internal/metrics(?:/|%2f|$) { return 404; }") == 2


def test_nginx_renderer_rejects_missing_and_unknown_placeholders() -> None:
    renderer = _renderer()
    with pytest.raises(SystemExit):
        renderer.render("ssl_certificate ${SSL_CERT};", {})
    with pytest.raises(SystemExit):
        renderer.render("${NOT_ALLOWED}", {**RENDER_ENV, "NOT_ALLOWED": "x"})
    with pytest.raises(SystemExit):
        renderer.render("${PROD_DOMAIN}", {**RENDER_ENV, "PROD_DOMAIN": ""})


# --- Release/rollback scripts ---------------------------------------------


def test_scripts_have_valid_bash_syntax() -> None:
    assert shutil.which("bash") is not None
    for name in ("production_lib.sh", "release.sh", "rollback.sh", "profile.sh"):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / "infra/scripts" / name)],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, (name, result.stderr)


def test_release_refuses_missing_env(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    env_file.write_text(
        "\n".join(
            line
            for line in env_file.read_text().splitlines()
            if not line.startswith("POSTGRES_PASSWORD=")
        )
        + "\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    env = _script_env(tmp_path, certs, env_file, tools)
    result = _run_script("release.sh", ["--check"], env)
    assert result.returncode != 0
    assert "POSTGRES_PASSWORD" in result.stderr
    assert "compose build" not in _calls(tmp_path)


def _backup_env_check(
    tmp_path: Path,
    certs: Path,
    tools: tuple[Path, Path, Path, Path],
    **overrides: str,
) -> subprocess.CompletedProcess[str]:
    env_file = _write_env(tmp_path, certs, **overrides)
    return _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )


def test_release_backup_missing_target_fails_before_docker(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, BACKUP_TARGET_URI="")
    assert result.returncode != 0
    assert "BACKUP_TARGET_URI" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_missing_passphrase_fails(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_FILE="",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE" in result.stderr


@pytest.mark.parametrize("name", ("BACKUP_KEY_ID", "S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"))
def test_release_backup_missing_owner_input_fails(tmp_path: Path, name: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, **{name: ""})

    assert result.returncode != 0
    assert name in result.stderr
    assert _calls(tmp_path) == ""


@pytest.mark.parametrize(
    "uri",
    (
        "not-s3",
        "s3://",
        "s3://user:pass@drill-bucket/backups",
        "s3://drill-bucket/backups?token=secret",
        "s3://drill-bucket/backups#fragment",
    ),
)
def test_release_backup_invalid_uri_rejected(tmp_path: Path, uri: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, BACKUP_TARGET_URI=uri)
    assert result.returncode != 0
    assert "BACKUP_TARGET_URI" in result.stderr
    assert _calls(tmp_path) == ""


@pytest.mark.parametrize("value", ("5000000000", "1000000"))
def test_release_backup_valid_single_put_limit_accepted(tmp_path: Path, value: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, S3_MAX_SINGLE_PUT_BYTES=value)

    assert result.returncode == 0, result.stderr
    assert "S3_MAX_SINGLE_PUT_BYTES" not in result.stderr


@pytest.mark.parametrize("value", ("0", "-1", "5000000001", "not-a-number"))
def test_release_backup_invalid_single_put_limit_rejected(tmp_path: Path, value: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, S3_MAX_SINGLE_PUT_BYTES=value)

    assert result.returncode != 0
    assert "S3_MAX_SINGLE_PUT_BYTES" in result.stderr
    assert _calls(tmp_path) == ""


@pytest.mark.parametrize(
    "flag",
    (
        "BACKUP_ENCRYPTION_REQUIRED",
        "BACKUP_UPLOAD_REQUIRED",
        "BACKUP_REQUIRE_RESTORE_VERIFICATION",
        "BA_BACKUP_CHECK_ENABLED",
    ),
)
def test_release_backup_disabled_flag_rejected(tmp_path: Path, flag: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, **{flag: "False"})
    assert result.returncode != 0
    assert flag in result.stderr
    assert _calls(tmp_path) == ""


@pytest.mark.parametrize(
    "flag",
    ("BROWSER_AUTOTEST_ENABLED", "PUBLISH_REQUIRE_BROWSER_AUTOTEST"),
)
def test_release_browser_publish_gate_disabled_rejected(tmp_path: Path, flag: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, **{flag: "False"})
    assert result.returncode != 0
    assert flag in result.stderr
    assert _calls(tmp_path) == ""


@pytest.mark.parametrize(
    "flag",
    ("BROWSER_AUTOTEST_ENABLED", "PUBLISH_REQUIRE_BROWSER_AUTOTEST"),
)
def test_release_missing_browser_flag_rejected(tmp_path: Path, flag: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    env_file.write_text(
        "\n".join(
            line for line in env_file.read_text().splitlines() if not line.startswith(f"{flag}=")
        )
        + "\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    result = _run_script("release.sh", ["--check"], _script_env(tmp_path, certs, env_file, tools))
    assert result.returncode != 0
    assert flag in result.stderr
    assert _calls(tmp_path) == ""


def test_release_browser_insecure_tls_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BROWSER_AUTOTEST_INSECURE_TLS="true",
    )
    assert result.returncode != 0
    assert "BROWSER_AUTOTEST_INSECURE_TLS" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_browser_report_max_age_must_be_positive(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS="0",
    )
    assert result.returncode != 0
    assert "BROWSER_AUTOTEST_REPORT_MAX_AGE_SECONDS" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_invalid_key_id_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, BACKUP_KEY_ID="bad key")
    assert result.returncode != 0
    assert "BACKUP_KEY_ID" in result.stderr


def test_release_backup_short_passphrase_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(tmp_path, certs, tools, BACKUP_PASSPHRASE="short")
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE" in result.stderr


def test_release_backup_empty_passphrase_file_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("", encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_HOST_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_both_passphrase_modes_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("drill-only-passphrase\n", encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="drill-inline-passphrase",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "mutually exclusive" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_host_path_requires_file_mode(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("drill-only-passphrase\n", encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_file_requires_host_path(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE="",
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_HOST_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_file_accepted(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("drill-only-passphrase\n", encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode == 0, result.stderr
    assert "drill-only-passphrase" not in result.stdout
    assert "drill-only-passphrase" not in result.stderr
    assert "drill-only-passphrase" not in _calls(tmp_path)


def test_release_backup_passphrase_file_short_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("short\n", encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_HOST_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_file_too_long_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("x" * 1026, encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_HOST_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_missing_file_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(tmp_path / "missing-passphrase"),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_HOST_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_file_container_path_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("drill-only-passphrase\n", encoding="utf-8")
    secret_file.chmod(0o600)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/secrets/other",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_file_mode_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    secret_file = tmp_path / "backup-passphrase"
    secret_file.write_text("drill-only-passphrase\n", encoding="utf-8")
    secret_file.chmod(0o644)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(secret_file),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "BACKUP_PASSPHRASE_HOST_FILE" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_passphrase_file_symlink_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    target = tmp_path / "backup-passphrase-target"
    target.write_text("drill-only-passphrase\n", encoding="utf-8")
    target.chmod(0o600)
    link = tmp_path / "backup-passphrase-link"
    link.symlink_to(target)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        BACKUP_PASSPHRASE="",
        BACKUP_PASSPHRASE_HOST_FILE=str(link),
        BACKUP_PASSPHRASE_FILE="/run/backup-secret/backup_passphrase",
    )
    assert result.returncode != 0
    assert "symlink" in result.stderr
    assert _calls(tmp_path) == ""


def test_release_backup_http_s3_endpoint_rejected(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        S3_ENDPOINT="http://synthetic.invalid",
    )
    assert result.returncode != 0
    assert "S3_ENDPOINT" in result.stderr


def test_release_backup_static_credential_pair_required(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    result = _backup_env_check(
        tmp_path,
        certs,
        tools,
        S3_ACCESS_KEY="drill-access",
        S3_SECRET_KEY="",
    )
    assert result.returncode != 0
    assert "S3_SECRET_KEY" in result.stderr


def test_release_requires_explicit_backup_check_flag(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    env_file.write_text(
        "\n".join(
            line
            for line in env_file.read_text().splitlines()
            if not line.startswith("BA_BACKUP_CHECK_ENABLED=")
        )
        + "\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "BA_BACKUP_CHECK_ENABLED" in result.stderr


def test_release_refuses_dev_domain_and_self_signed_cert(tmp_path: Path) -> None:
    tools = _fake_tools(tmp_path)
    certs = _certs(tmp_path)
    env_file = _write_env(
        tmp_path, certs, PROD_DOMAIN="portal.test", PORTAL_ORIGIN="https://portal.test:18443"
    )
    result = _run_script("release.sh", ["--check"], _script_env(tmp_path, certs, env_file, tools))
    assert result.returncode != 0
    assert "dev/test/local" in result.stderr

    self_signed = _certs(tmp_path / "self", self_signed=True)
    env_file = _write_env(tmp_path, self_signed)
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, self_signed, env_file, tools),
    )
    assert result.returncode != 0
    assert "self-signed" in result.stderr


def test_release_rejects_mismatched_cert_key(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    portal_key = certs / "portal/privkey.pem"
    shutil.copyfile(certs / "games/privkey.pem", portal_key)
    portal_key.chmod(0o644)
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "does not match" in result.stderr


def test_release_rejects_unsafe_cert_path_and_non_main_branch(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    unsafe = _write_env(
        tmp_path,
        certs,
        SSL_CERT="/etc/nginx/certs/../etc/shadow",
    )
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, unsafe, tools),
    )
    assert result.returncode != 0
    assert "must not contain .." in result.stderr

    env_file = _write_env(tmp_path, certs)
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools, FAKE_GIT_BRANCH="infra/unsafe"),
    )
    assert result.returncode != 0
    assert "refusing production release from branch" in result.stderr


def test_release_rejects_group_readable_state(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    state_path = _write_state(
        tmp_path,
        [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z"],
    )
    state_path.chmod(0o644)
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "must not be group/world readable" in result.stderr


def test_release_success_records_immutable_state(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    env = _script_env(tmp_path, certs, env_file, tools)
    result = _run_script("release.sh", [], env)
    assert result.returncode == 0, result.stderr
    history = (tmp_path / "state/releases.log").read_text(encoding="utf-8").splitlines()
    assert history == [f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|{history[0].split('|')[2]}"]
    assert not (tmp_path / "state/pending-release").exists()
    calls = _calls(tmp_path)
    assert calls.count("manage.py migrate --noinput") == 1
    assert calls.count("manage.py collectstatic --noinput") == 1
    assert calls.count("--no-deps backup-secret-init") == 1
    assert calls.index("backup-secret-init") < calls.index("manage.py migrate --noinput")
    prepare_line = next(line for line in calls.splitlines() if "backup-secret-init" in line)
    assert "--profile backup-secret-init" in prepare_line
    start_line = next(line for line in calls.splitlines() if "--profile beat up" in line)
    assert "backup-secret-init" not in start_line
    assert "--profile backup" not in start_line
    assert "--profile restore-check" not in start_line
    assert "drill-only-passphrase" not in result.stdout
    assert "drill-only-passphrase" not in result.stderr
    assert "drill-only-passphrase" not in calls
    assert history[0].startswith(f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|")
    assert ":latest" not in calls and ":dev" not in calls
    assert "--scale beat=1" in calls
    assert f"IMAGE_TAG=sha-{PRODUCT_SHA}" in calls


def test_bootstrap_first_release_skips_readyz_gate(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    result = _run_script(
        "release.sh",
        ["--bootstrap"],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/readyz"),
    )
    assert result.returncode == 0, result.stderr
    history = (tmp_path / "state/releases.log").read_text(encoding="utf-8").splitlines()
    assert len(history) == 1
    assert history[0].startswith(f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|")
    assert not (tmp_path / "state/pending-release").exists()
    calls = _calls(tmp_path)
    assert "/healthz" in calls
    assert "/en/" in calls
    assert "/readyz" not in calls


def test_bootstrap_refuses_when_successful_history_exists(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "release.sh",
        ["--bootstrap"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "bootstrap is allowed only" in result.stderr
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    assert not (tmp_path / "state/pending-release").exists()
    calls = _calls(tmp_path)
    assert "compose build" not in calls
    assert "--force-recreate" not in calls


def test_smoke_failure_preserves_previous_state(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    old = f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z"
    state_path = _write_state(tmp_path, [old])
    env = _script_env(
        tmp_path,
        certs,
        env_file,
        tools,
        FAKE_CURL_FAIL_ON="/readyz",
    )
    result = _run_script("release.sh", [], env)
    assert result.returncode != 0
    assert state_path.read_text(encoding="utf-8").strip() == old
    assert "smoke readyz failed" in result.stderr
    pending = _pending(tmp_path)
    assert pending["tag"] == f"sha-{PRODUCT_SHA}"
    assert pending["sha"] == PRODUCT_SHA
    assert pending["last_good"] == f"sha-{SECOND_SHA}"
    assert pending["phase"] == "post_services"
    assert f"sha-{PRODUCT_SHA}" not in state_path.read_text(encoding="utf-8")


# --- Pending/failed release recovery --------------------------------------


def test_pending_failed_c_keeps_last_known_good_b(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-02T00:00:00Z",
        f"sha-{THIRD_SHA}|{THIRD_SHA}|2026-11-01T00:00:00Z",
    ]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/readyz"),
    )
    assert result.returncode != 0
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    pending = _pending(tmp_path)
    assert pending["tag"] == f"sha-{PRODUCT_SHA}"
    assert pending["sha"] == PRODUCT_SHA
    assert pending["last_good"] == f"sha-{SECOND_SHA}"
    assert pending["phase"] == "post_services"
    assert f"sha-{PRODUCT_SHA}" not in state_path.read_text(encoding="utf-8")


def test_pending_recovery_after_only_one_successful_release(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    failed = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/readyz"),
    )
    assert failed.returncode != 0
    assert _pending(tmp_path)["last_good"] == f"sha-{SECOND_SHA}"

    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "state/pending-release").exists()
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    recreate = next(line for line in _calls(tmp_path).splitlines() if "--force-recreate" in line)
    assert recreate.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")


def test_release_failure_before_migrations_does_not_create_pending(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_DOCKER_FAIL_ON="check --deploy"),
    )
    assert result.returncode != 0
    assert not (tmp_path / "state/pending-release").exists()
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    calls = _calls(tmp_path)
    assert "--force-recreate" not in calls
    assert "--scale beat=1" not in calls


def test_migration_failure_keeps_pending_phase_without_db_rollback(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_DOCKER_FAIL_ON="manage.py migrate"),
    )
    assert result.returncode != 0
    pending = _pending(tmp_path)
    assert pending["phase"] == "migrating"
    assert pending["last_good"] == f"sha-{SECOND_SHA}"
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    calls = _calls(tmp_path)
    assert "manage.py migrate --noinput" in calls
    assert "pg_restore" not in calls
    assert "migrate --fake" not in calls
    assert "--force-recreate" not in calls


def test_failure_after_app_services_keeps_pending_and_actual_candidate(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/readyz"),
    )
    assert result.returncode != 0
    assert _pending(tmp_path)["phase"] == "post_services"
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    up = next(line for line in _calls(tmp_path).splitlines() if "--scale beat=1" in line)
    assert up.startswith(f"IMAGE_TAG=sha-{PRODUCT_SHA} ")


def test_rollback_with_pending_uses_last_known_good_not_history_second(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-02T00:00:00Z",
        f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-11-01T00:00:00Z",
    ]
    state_path = _write_state(tmp_path, history)
    failed = _run_script(
        "release.sh",
        [],
        _script_env(
            tmp_path,
            certs,
            env_file,
            tools,
            FAKE_GIT_SHA=THIRD_SHA,
            FAKE_CURL_FAIL_ON="/readyz",
        ),
    )
    assert failed.returncode != 0
    assert _pending(tmp_path)["last_good"] == f"sha-{SECOND_SHA}"

    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    calls = _calls(tmp_path)
    assert f"image inspect ba/app:sha-{SECOND_SHA}" in calls
    assert f"image inspect ba/app:sha-{PRODUCT_SHA}" not in calls
    recreate = next(line for line in calls.splitlines() if "--force-recreate" in line)
    assert recreate.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")


def test_pending_rollback_clears_marker_only_after_health(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(tmp_path, [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"])
    _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "state/pending-release").exists()
    calls = _calls(tmp_path)
    assert "/healthz" in calls
    assert "/en/" in calls


def test_failed_pending_rollback_preserves_pending_and_history(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
    )
    before = pending_path.read_text(encoding="utf-8")
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/en/"),
    )
    assert result.returncode != 0
    assert pending_path.read_text(encoding="utf-8") == before
    assert state_path.read_text(encoding="utf-8").splitlines() == history


def test_new_release_refuses_unresolved_pending_before_changes(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
    )
    before = pending_path.read_text(encoding="utf-8")
    result = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "unresolved pending release" in result.stderr
    assert pending_path.read_text(encoding="utf-8") == before
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    calls = _calls(tmp_path)
    assert "compose build" not in calls
    assert "--force-recreate" not in calls


def test_first_failed_release_without_last_good_refuses_rollback(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    failed = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/readyz"),
    )
    assert failed.returncode != 0
    pending = _pending(tmp_path)
    assert pending["last_good"] == "none"
    assert pending["phase"] == "post_services"
    assert not (tmp_path / "state/releases.log").exists()

    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "no last-known-good" in result.stderr
    assert (tmp_path / "state/pending-release").exists()
    assert not (tmp_path / "state/releases.log").exists()


def test_interrupted_success_commit_is_reconciled_before_normal_rollback(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [
        f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T01:00:00Z",
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z",
    ]
    state_path = _write_state(tmp_path, history)
    _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
        phase="post_services",
        started="2026-12-02T00:00:00Z",
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "state/pending-release").exists()
    assert state_path.read_text(encoding="utf-8").splitlines() == [
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"
    ]
    recreate = next(line for line in _calls(tmp_path).splitlines() if "--force-recreate" in line)
    assert recreate.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")


def test_release_reconciles_committed_pending_before_preflight(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [
        f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T01:00:00Z",
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z",
    ]
    state_path = _write_state(tmp_path, history)
    _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
        phase="post_services",
        started="2026-12-02T00:00:00Z",
    )
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "state/pending-release").exists()
    assert state_path.read_text(encoding="utf-8").splitlines() == history


def test_stale_same_tag_pending_is_not_treated_as_committed(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-11-01T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-10-01T00:00:00Z",
        ],
    )
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
        phase="post_services",
        started="2026-12-02T00:00:00Z",
    )
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "unresolved pending release" in result.stderr
    assert pending_path.exists()


def test_switching_failure_keeps_pending_phase(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "release.sh",
        [],
        _script_env(tmp_path, certs, env_file, tools, FAKE_DOCKER_FAIL_ON="--profile beat up"),
    )
    assert result.returncode != 0
    pending = _pending(tmp_path)
    assert pending["phase"] == "switching"
    assert pending["tag"] == f"sha-{PRODUCT_SHA}"
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    up = next(line for line in _calls(tmp_path).splitlines() if "--profile beat up" in line)
    assert up.startswith(f"IMAGE_TAG=sha-{PRODUCT_SHA} ")


def test_group_readable_pending_state_fails_closed(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(tmp_path, [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"])
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
    )
    pending_path.chmod(0o644)
    result = _run_script(
        "release.sh",
        ["--check"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "pending release state must not be group/world readable" in result.stderr
    assert pending_path.exists()


def test_pending_last_good_missing_from_history_fails_closed(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(tmp_path, [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"])
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{THIRD_SHA}",
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "last-known-good" in result.stderr
    assert "is not in successful history" in result.stderr
    assert pending_path.exists()


def test_corrupt_pending_state_fails_closed(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(tmp_path, [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"])
    pending_path = tmp_path / "state/pending-release"
    pending_path.write_text("not-a-valid-pending-state\n", encoding="utf-8")
    pending_path.chmod(0o600)
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "pending release state is corrupt" in result.stderr
    assert pending_path.read_text(encoding="utf-8") == "not-a-valid-pending-state\n"


def test_rollback_refuses_incomplete_backup_env_before_mutations(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    env_file.write_text(
        "\n".join(
            line
            for line in env_file.read_text().splitlines()
            if not line.startswith("BACKUP_TARGET_URI=")
        )
        + "\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    history = [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-11-01T00:00:00Z"]
    state_path = _write_state(tmp_path, history)
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{PRODUCT_SHA}",
        sha=PRODUCT_SHA,
        last_good=f"sha-{SECOND_SHA}",
    )
    pending_before = pending_path.read_text(encoding="utf-8")
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "BACKUP_TARGET_URI" in result.stderr
    assert _calls(tmp_path) == ""
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    assert pending_path.read_text(encoding="utf-8") == pending_before


@pytest.mark.parametrize("service", ("backup", "restore-check"))
def test_rollback_refuses_active_profile_job_before_mutations(tmp_path: Path, service: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [
        f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
    ]
    state_path = _write_state(tmp_path, history)
    pending_path = _write_pending(
        tmp_path,
        tag=f"sha-{THIRD_SHA}",
        sha=THIRD_SHA,
        last_good=f"sha-{SECOND_SHA}",
    )
    pending_before = pending_path.read_text(encoding="utf-8")
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools, FAKE_RUNNING_SERVICES=service),
    )
    assert result.returncode != 0
    assert service in result.stderr
    assert "wait for it to finish" in result.stderr
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    assert pending_path.read_text(encoding="utf-8") == pending_before
    calls = _calls(tmp_path)
    assert "manage.py collectstatic" not in calls
    assert "--force-recreate" not in calls
    assert "image inspect" not in calls
    assert "backup-secret-init" not in calls
    for status in ("running", "restarting", "paused"):
        assert f"--status {status}" in calls
    ps_line = next(line for line in calls.splitlines() if " ps " in line)
    assert ps_line.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")
    assert "--all" in ps_line


@pytest.mark.parametrize(
    ("service", "status", "start"),
    (
        ("backup", "running", "up"),
        ("restore-check", "paused", "up"),
        ("backup", "running", "run"),
    ),
)
def test_rollback_detects_real_compose_profile_job(
    tmp_path: Path, service: str, status: str, start: str
) -> None:
    """Real Docker Compose proof for active backup/restore-check detection."""
    if shutil.which("docker") is None:
        pytest.skip("docker is required")
    if subprocess.run(["docker", "info"], capture_output=True, text=True).returncode != 0:
        pytest.skip("docker daemon is unavailable")

    project = f"ba-profile-{uuid.uuid4().hex[:12]}"
    compose_root = tmp_path / "real-compose"
    compose_root.mkdir()
    image = (
        "nginxinc/nginx-unprivileged:1.29-alpine@sha256:"
        "0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6"
    )
    (compose_root / "compose.yml").write_text(
        f"""services:
  {service}:
    image: {image}
    profiles: ["{service}"]
    command: ["sleep", "300"]
""",
        encoding="utf-8",
    )
    (compose_root / "compose.prod.yml").write_text("services: {}\n", encoding="utf-8")
    base = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        str(compose_root / "compose.yml"),
        "--profile",
        service,
    ]
    try:
        if start == "run":
            subprocess.run(
                base + ["run", "-d", "--no-deps", service],
                cwd=compose_root,
                capture_output=True,
                text=True,
                check=True,
            )
        else:
            subprocess.run(
                base + ["up", "-d", service],
                cwd=compose_root,
                capture_output=True,
                text=True,
                check=True,
            )
        running = ""
        for _ in range(30):
            check = subprocess.run(
                base + ["ps", "--all", "--status", "running", "--services"],
                cwd=compose_root,
                capture_output=True,
                text=True,
                check=True,
            )
            running = check.stdout
            if service in running.splitlines():
                break
            time.sleep(0.5)
        assert service in running.splitlines()
        if status == "paused":
            container = subprocess.run(
                base + ["ps", "-q", service],
                cwd=compose_root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            assert container
            subprocess.run(["docker", "pause", container], check=True)
            paused = subprocess.run(
                base + ["ps", "--all", "--status", "paused", "--services"],
                cwd=compose_root,
                capture_output=True,
                text=True,
                check=True,
            )
            assert service in paused.stdout.splitlines()

        env = dict(os.environ)
        certs = _certs(tmp_path)
        env_file = _write_env(tmp_path, certs)
        history = [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ]
        state_path = _write_state(tmp_path, history)
        call_log = tmp_path / "rollback-calls.log"
        real_docker = shutil.which("docker")
        assert real_docker
        wrapper = tmp_path / "docker-real-ps"
        _write_exe(
            wrapper,
            """#!/usr/bin/env bash
printf 'IMAGE_TAG=%s %s\\n' "${IMAGE_TAG:-}" "$*" >> "$ROLLBACK_CALL_LOG"
if [[ "$*" == "compose version --short" ]]; then
    exec "$REAL_DOCKER_BIN" "$@"
fi
if [[ "$*" == *" ps "* && "$*" == *" --status "* && "$*" == *" --services"* ]]; then
    exec "$REAL_DOCKER_BIN" "$@"
fi
exit 0
""",
        )
        env.update(
            {
                "BA_REPO_ROOT": str(compose_root),
                "PROD_COMPOSE_PROJECT": project,
                "PROD_ENV_FILE": str(env_file),
                "RELEASE_STATE_DIR": str(tmp_path / "state"),
                "DOCKER_BIN": str(wrapper),
                "REAL_DOCKER_BIN": real_docker,
                "ROLLBACK_CALL_LOG": str(call_log),
                "PYTHON_BIN": sys.executable,
            }
        )
        result = subprocess.run(
            ["bash", str(ROOT / "infra/scripts/rollback.sh"), "--confirm"],
            cwd=compose_root,
            capture_output=True,
            text=True,
            env=env,
        )
        assert result.returncode != 0
        assert service in result.stderr
        assert "wait for it to finish" in result.stderr
        assert state_path.read_text(encoding="utf-8").splitlines() == history
        assert not (tmp_path / "state/pending-release").exists()
        calls = call_log.read_text(encoding="utf-8")
        assert "compose version --short" in calls
        assert " ps " in calls
        assert "--status" in calls
        ps_line = next(line for line in calls.splitlines() if " ps " in line)
        assert ps_line.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")
        assert "--all" in ps_line
        assert "manage.py collectstatic" not in calls
        assert "--force-recreate" not in calls
        assert "image inspect" not in calls
        assert "backup-secret-init" not in calls
        assert " config --quiet" not in calls
        for status in ("running", "restarting", "paused"):
            assert f"--status {status}" in calls
    finally:
        subprocess.run(
            base + ["down", "--remove-orphans"],
            cwd=compose_root,
            capture_output=True,
            text=True,
        )
        ids = subprocess.run(
            base + ["ps", "-aq"],
            cwd=compose_root,
            capture_output=True,
            text=True,
        ).stdout.split()
        if ids:
            subprocess.run(
                ["docker", "rm", "-f", *ids],
                capture_output=True,
                text=True,
            )


def test_rollback_fails_closed_when_secret_init_fails(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    history = [
        f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
    ]
    state_path = _write_state(tmp_path, history)
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(
            tmp_path,
            certs,
            env_file,
            tools,
            FAKE_DOCKER_FAIL_ON="backup-secret-init",
        ),
    )
    assert result.returncode != 0
    assert "failed to materialize the backup passphrase secret" in result.stderr
    assert state_path.read_text(encoding="utf-8").splitlines() == history
    calls = _calls(tmp_path)
    assert "backup-secret-init" in calls
    assert "manage.py collectstatic" not in calls
    assert "--force-recreate" not in calls


def test_rollback_does_not_start_profile_services(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    calls = _calls(tmp_path)
    assert "--profile backup up" not in calls
    assert "--profile restore-check up" not in calls
    assert "--profile backup run" not in calls
    assert "--profile restore-check run" not in calls
    assert "--profile backup stop" not in calls
    assert "--profile restore-check stop" not in calls
    assert calls.count("--no-deps backup-secret-init") == 1
    assert calls.index("backup-secret-init") < calls.index("manage.py collectstatic")
    up = next(line for line in calls.splitlines() if "--force-recreate" in line)
    assert up.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")


@pytest.mark.parametrize("service", ("backup", "restore-check"))
def test_profile_uses_current_immutable_release_image(tmp_path: Path, service: str) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(
        tmp_path,
        [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z"],
    )
    result = _run_script(
        "profile.sh",
        [service],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    calls = _calls(tmp_path)
    assert calls.count("--no-deps backup-secret-init") == 1
    assert calls.index("backup-secret-init") < calls.index(f"--profile {service} run")
    run = next(
        line for line in calls.splitlines() if f"--profile {service} run --rm {service}" in line
    )
    assert run.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")
    assert ":dev" not in calls and ":latest" not in calls


def test_profile_after_rollback_uses_rolled_back_image(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    rollback = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert rollback.returncode == 0, rollback.stderr
    profile = _run_script(
        "profile.sh",
        ["backup"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert profile.returncode == 0, profile.stderr
    calls = _calls(tmp_path)
    assert calls.count("--no-deps backup-secret-init") == 2
    assert calls.index("backup-secret-init") < calls.index("--profile backup run")
    run = next(line for line in calls.splitlines() if "--profile backup run --rm backup" in line)
    assert run.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")


def test_profile_refuses_incomplete_backup_env_before_run(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs, BACKUP_TARGET_URI="")
    _write_state(
        tmp_path,
        [f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z"],
    )
    result = _run_script(
        "profile.sh",
        ["backup"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "BACKUP_TARGET_URI" in result.stderr
    assert _calls(tmp_path) == ""


def test_rollback_requires_confirmation_before_docker(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    result = _run_script("rollback.sh", [], _script_env(tmp_path, certs, env_file, tools))
    assert result.returncode == 2
    assert _calls(tmp_path) == ""


def test_rollback_does_not_depend_on_readyz(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools, FAKE_CURL_FAIL_ON="/readyz"),
    )
    assert result.returncode == 0, result.stderr
    calls = _calls(tmp_path)
    assert "/healthz" in calls
    assert "/en/" in calls
    assert "/readyz" not in calls


def test_rollback_requires_prod_domain_for_smoke(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    env_file.write_text(
        "\n".join(
            line
            for line in env_file.read_text().splitlines()
            if not line.startswith("PROD_DOMAIN=")
        )
        + "\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode != 0
    assert "PROD_DOMAIN" in result.stderr


def test_rollback_does_not_require_certs_or_legal_env(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    filtered = [
        line
        for line in env_file.read_text().splitlines()
        if not line.startswith(
            (
                "EMAIL_HOST=",
                "RELEASE_GIT_REF=",
                "TERMS_VERSION=",
                "PRIVACY_VERSION=",
                "SSL_CERT=",
                "SSL_KEY=",
                "GAMES_SSL_CERT=",
                "GAMES_SSL_KEY=",
            )
        )
    ]
    env_file.write_text("\n".join(filtered) + "\n", encoding="utf-8")
    env_file.chmod(0o600)
    _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr


def test_rollback_uses_previous_tag_and_checks_health(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    state_path = _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    result = _run_script(
        "rollback.sh",
        ["--confirm"],
        _script_env(tmp_path, certs, env_file, tools),
    )
    assert result.returncode == 0, result.stderr
    assert state_path.read_text(encoding="utf-8").splitlines() == [
        f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z"
    ]
    calls = _calls(tmp_path)
    assert f"image inspect ba/app:sha-{SECOND_SHA}" in calls
    assert "--force-recreate" in calls
    assert "manage.py collectstatic --noinput" in calls
    recreate_line = next(line for line in calls.splitlines() if "--force-recreate" in line)
    assert recreate_line.startswith(f"IMAGE_TAG=sha-{SECOND_SHA} ")
    assert "manage.py migrate" not in calls
    assert "down -v" not in calls
    assert "pg_restore" not in calls
    assert "migrate --fake" not in calls


def test_rollback_refuses_missing_previous_image(tmp_path: Path) -> None:
    certs = _certs(tmp_path)
    tools = _fake_tools(tmp_path)
    env_file = _write_env(tmp_path, certs)
    state_path = _write_state(
        tmp_path,
        [
            f"sha-{PRODUCT_SHA}|{PRODUCT_SHA}|2026-12-02T00:00:00Z",
            f"sha-{SECOND_SHA}|{SECOND_SHA}|2026-12-01T00:00:00Z",
        ],
    )
    before = state_path.read_text(encoding="utf-8")
    env = _script_env(tmp_path, certs, env_file, tools, FAKE_IMAGE_MISSING="1")
    result = _run_script("rollback.sh", ["--confirm"], env)
    assert result.returncode != 0
    assert "not present locally" in result.stderr
    assert state_path.read_text(encoding="utf-8") == before


def test_scripts_do_not_contain_destructive_database_or_volume_commands() -> None:
    lines: list[str] = []
    for name in ("release.sh", "rollback.sh", "production_lib.sh"):
        for line in (ROOT / "infra/scripts" / name).read_text(encoding="utf-8").splitlines():
            if not line.lstrip().startswith("#"):
                lines.append(line)
    code = "\n".join(lines)
    for forbidden in (
        "down -v",
        "volume rm",
        "DROP DATABASE",
        "pg_restore",
        "migrate --fake",
        "restore.sh",
    ):
        assert forbidden not in code, forbidden


@pytest.mark.parametrize(
    ("portal", "games"),
    [
        ("skipster.games", "skipster.games"),
        ("skipster.games", "games.skipster.games"),
        ("www.skipster.games", "skipster.games"),
        ("portal.example.co.uk", "games.example.co.uk"),
        ("skipster.games", "co.uk"),
        ("skipster.games", "sub.runtime.net"),
        ("skipster.games", "127.0.0.1"),
        ("skipster.games", "games.net."),
        ("skipster.games", "a" * 64 + ".net"),
    ],
)
def test_renderer_rejects_unsuitable_game_domains(portal: str, games: str) -> None:
    with pytest.raises(SystemExit, match="DOMAIN"):
        _renderer().render(
            "${PROD_DOMAIN}", {**RENDER_ENV, "PROD_DOMAIN": portal, "GAMES_DOMAIN": games}
        )


def test_site_separation_uses_public_suffix_list(monkeypatch: pytest.MonkeyPatch) -> None:
    renderer = _renderer()
    renderer.validate_domains("portal.example.co.uk", "runtime.co.uk")
    renderer.validate_domains("skipster.games", "skipster-runtime.test")

    def unavailable(name: str) -> None:
        raise OSError

    monkeypatch.setattr(renderer.ctypes, "CDLL", unavailable)
    with pytest.raises(SystemExit, match="libpsl"):
        renderer.validate_domains("skipster.games", "runtime.net")


def test_release_rejects_shared_site_before_deployment(tmp_path: Path) -> None:
    tools = _fake_tools(tmp_path)
    certs = _certs(tmp_path)
    env_file = _write_env(tmp_path, certs, GAMES_DOMAIN="games.breaktime-prod.net")
    result = _run_script("release.sh", ["--check"], _script_env(tmp_path, certs, env_file, tools))
    assert result.returncode != 0
    assert "separate registrable domains" in result.stderr
    assert not (tmp_path / "prod.conf").exists()
    assert "docker " not in _calls(tmp_path)


def test_release_detached_head_requires_matching_tag(tmp_path: Path) -> None:
    """Run only the Git preflight in a disposable repository, without Docker."""
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "BA_REPO_ROOT": str(tmp_path),
    }

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
            cwd=tmp_path,
            env=env,
            text=True,
        ).strip()

    def check(ref: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                "bash",
                "-euc",
                'source "$1"; validate_git; echo "$IMAGE_TAG"',
                "test",
                str(ROOT / "infra/scripts/production_lib.sh"),
            ],
            cwd=tmp_path,
            env={**env, "RELEASE_GIT_REF": ref},
            capture_output=True,
            text=True,
        )

    git("init", "-b", "main")
    git("commit", "--allow-empty", "-m", "base")
    git("tag", "previous")
    git("commit", "--allow-empty", "-m", "candidate")
    sha = git("rev-parse", "HEAD")
    assert check("main").stdout.strip() == f"sha-{sha}"
    git("switch", "-c", "release/next")
    assert check("release/next").returncode == 0
    git("switch", "--detach")
    for ref in ("HEAD", sha, "main", "release/next", "previous"):
        assert check(ref).returncode != 0, ref
    git("tag", "candidate")
    git("tag", "-a", "v1", "-m", "version 1")
    for ref in ("candidate", "v1", "refs/tags/v1"):
        assert check(ref).stdout.strip() == f"sha-{sha}"
    for ref in ("HEAD", sha, "v1^0", "refs/heads/main", "previous"):
        assert check(ref).returncode != 0, ref


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("DEFAULT_FROM_EMAIL", "@portal.test"),
        ("DEFAULT_FROM_EMAIL", "player@"),
        ("DEFAULT_FROM_EMAIL", "player@@portal.test"),
        ("DEFAULT_FROM_EMAIL", "one@portal.test,two@portal.test"),
        ("DEFAULT_FROM_EMAIL", "one@-portal.test"),
        ("DEFAULT_FROM_EMAIL", "two words@portal.test"),
        ("EMAIL_HOST", "smtp://mail.portal.test"),
        ("EMAIL_HOST", "mail.portal.test:587"),
        ("EMAIL_HOST", "mail portal.test"),
        ("EMAIL_PORT", "18446744073709551617"),
        ("EMAIL_PORT", "099999"),
    ],
)
def test_release_invalid_smtp_before_docker(tmp_path: Path, field: str, value: str) -> None:
    certs = _certs(tmp_path)
    env_file = _write_env(tmp_path, certs, **{field: value})
    env = _script_env(tmp_path, certs, env_file, _fake_tools(tmp_path))
    result = _run_script("release.sh", ["--check"], env)
    assert result.returncode != 0
    assert field in result.stderr
    assert value not in result.stderr
    assert _calls(tmp_path) == ""


@pytest.mark.parametrize("host", ["smtp.portal.test", "192.0.2.1", "2001:db8::1"])
def test_release_smtp_starttls(tmp_path: Path, host: str) -> None:
    certs = _certs(tmp_path)
    env_file = _write_env(
        tmp_path,
        certs,
        EMAIL_HOST=host,
        EMAIL_PORT="00587",
        DEFAULT_FROM_EMAIL="notifications+games@portal.test",
    )
    env = _script_env(tmp_path, certs, env_file, _fake_tools(tmp_path))
    result = _run_script("release.sh", ["--check"], env)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "source", ["Dockerfile", "compose.yml", "compose.prod.yml", "compose.staging.yml"]
)
def test_web_liveness_requires_exact_http_200(source: str) -> None:
    """Exercise real curl against local responses, including HTTPS redirects."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    if source == "Dockerfile":
        command = (ROOT / source).read_text().rsplit("HEALTHCHECK", 1)[1].split("CMD ", 1)[1]
    else:
        check = _load(source)["services"]["web"]["healthcheck"]["test"]
        command = check[1] if check[0] == "CMD-SHELL" else shlex.join(check[1:])
    url = "http://127.0.0.1:8000/healthz"
    assert url in command
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append((self.path, self.headers.get("X-Forwarded-Proto")))
            self.send_response(status)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            probe = command.replace(url, f"http://127.0.0.1:{server.server_port}/healthz")
            for status in (200, 301, 308, 204, 503):
                result = subprocess.run(
                    ["sh", "-c", probe],
                    env={"PATH": os.environ["PATH"]},
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
                assert (result.returncode == 0) == (status == 200), status
            assert seen == [("/healthz", "https")] * 5
        finally:
            server.shutdown()
            thread.join(timeout=2)
