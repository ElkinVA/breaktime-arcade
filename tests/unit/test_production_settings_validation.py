"""Production environment contract (config/settings/production_validation.py)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings.production_validation import validate_production_environment

ROOT = Path(__file__).resolve().parents[2]


def _valid_env() -> dict[str, str]:
    return {
        "DEBUG": "False",
        "DJANGO_SECRET_KEY": "a" * 64,
        "DJANGO_ALLOWED_HOSTS": "portal.breaktime-arcade.internal,127.0.0.1",
        "PORTAL_ORIGIN": "https://portal.breaktime-arcade.internal",
        "CSRF_TRUSTED_ORIGINS": "https://portal.breaktime-arcade.internal",
        "GAMES_DOMAIN": "games.breaktime-arcade.internal",
        "BA_GAMES_FRAME_SRC": "https://*.games.breaktime-arcade.internal",
        "DATABASE_URL": ("postgres://breaktime:" + "b" * 32 + "@db:5432/breaktime"),
        "POSTGRES_DB": "breaktime",
        "POSTGRES_USER": "breaktime",
        "POSTGRES_PASSWORD": "c" * 32,
        "REDIS_CACHE_URL": "redis://redis-cache:6379/1",
        "REDIS_BROKER_URL": "redis://redis-broker:6379/2",
        "CELERY_BROKER_URL": "redis://redis-broker:6379/2",
        "REDIS_THROTTLE_URL": "redis://redis-throttle:6379/0",
        "CELERY_ZIP_BROKER_URL": "redis://redis-zip:6379/0",
        "EMAIL_HOST": "smtp.breaktime-arcade.internal",
        "EMAIL_PORT": "587",
        "DEFAULT_FROM_EMAIL": "no-reply@breaktime-arcade.internal",
        "PROXY_SUBNET": "172.30.250.0/28",
        "TRUSTED_PROXY_IPS": "172.30.250.0/28",
    }


def _assert_problem(env: dict[str, str], fragment: str) -> None:
    with pytest.raises(ImproperlyConfigured) as error:
        validate_production_environment(env)
    assert fragment in str(error.value)


def test_valid_production_environment_passes() -> None:
    validate_production_environment(_valid_env())


def test_debug_true_is_rejected() -> None:
    env = _valid_env()
    env["DEBUG"] = "True"

    _assert_problem(env, "DEBUG must be False")


def test_empty_secret_is_rejected() -> None:
    env = _valid_env()
    env["DJANGO_SECRET_KEY"] = ""

    _assert_problem(env, "DJANGO_SECRET_KEY is required")


def test_short_and_placeholder_secret_are_rejected() -> None:
    short = _valid_env()
    short["DJANGO_SECRET_KEY"] = "short"
    _assert_problem(short, "at least 50 characters")

    placeholder = _valid_env()
    placeholder["DJANGO_SECRET_KEY"] = "django-insecure-" + "x" * 60
    _assert_problem(placeholder, "looks like a placeholder")


@pytest.mark.parametrize(
    "key",
    [
        "DATABASE_URL",
        "REDIS_CACHE_URL",
        "REDIS_BROKER_URL",
        "CELERY_BROKER_URL",
        "REDIS_THROTTLE_URL",
        "CELERY_ZIP_BROKER_URL",
        "DJANGO_ALLOWED_HOSTS",
        "CSRF_TRUSTED_ORIGINS",
        "GAMES_DOMAIN",
        "BA_GAMES_FRAME_SRC",
        "EMAIL_HOST",
        "DEFAULT_FROM_EMAIL",
        "PROXY_SUBNET",
        "TRUSTED_PROXY_IPS",
    ],
)
def test_missing_required_parameter_is_rejected(key: str) -> None:
    env = _valid_env()
    env.pop(key)

    _assert_problem(env, f"{key} is required")


def test_default_database_passwords_are_rejected() -> None:
    env = _valid_env()
    env["DATABASE_URL"] = "postgres://ba:ba@db:5432/ba"
    _assert_problem(env, "DATABASE_URL password")

    env = _valid_env()
    env["POSTGRES_PASSWORD"] = "ba"
    _assert_problem(env, "POSTGRES_PASSWORD")


def test_http_portal_origin_is_rejected() -> None:
    env = _valid_env()
    env["PORTAL_ORIGIN"] = "http://portal.breaktime-arcade.internal"

    _assert_problem(env, "PORTAL_ORIGIN must use https://")


def test_wildcard_and_local_only_hosts_are_rejected() -> None:
    wildcard = _valid_env()
    wildcard["DJANGO_ALLOWED_HOSTS"] = "*"
    _assert_problem(wildcard, "wildcard")

    local = _valid_env()
    local["DJANGO_ALLOWED_HOSTS"] = "127.0.0.1,localhost"
    _assert_problem(local, "at least one production host")


def test_placeholder_domains_are_rejected_in_strict_mode() -> None:
    env = _valid_env()
    env["GAMES_DOMAIN"] = "games.example.com"
    env["BA_GAMES_FRAME_SRC"] = "https://*.games.example.com"

    _assert_problem(env, "GAMES_DOMAIN must be a real production host")


def test_placeholder_domains_pass_only_in_config_check_mode() -> None:
    env = _valid_env()
    env["BA_CONFIG_CHECK"] = "1"
    env["DJANGO_ALLOWED_HOSTS"] = "portal.example.com,127.0.0.1"
    env["PORTAL_ORIGIN"] = "https://portal.example.com"
    env["CSRF_TRUSTED_ORIGINS"] = "https://portal.example.com"
    env["GAMES_DOMAIN"] = "games.example.com"
    env["BA_GAMES_FRAME_SRC"] = "https://*.games.example.com"
    env["EMAIL_HOST"] = "smtp.example.com"
    env["DEFAULT_FROM_EMAIL"] = "no-reply@example.com"

    validate_production_environment(env)


def test_broad_proxy_trust_is_rejected() -> None:
    env = _valid_env()
    env["PROXY_SUBNET"] = "10.0.0.0/8"
    env["TRUSTED_PROXY_IPS"] = "10.0.0.0/8"

    _assert_problem(env, "too broad")


def test_proxy_trust_must_match_the_proxy_subnet() -> None:
    env = _valid_env()
    env["TRUSTED_PROXY_IPS"] = "172.30.250.16/32"

    _assert_problem(env, "must match PROXY_SUBNET")


def test_secretless_zip_worker_is_exempt_but_still_rejects_debug() -> None:
    validate_production_environment({"BA_RUNTIME_ROLE": "zip-worker", "DEBUG": "False"})

    with pytest.raises(ImproperlyConfigured, match="DEBUG must be False"):
        validate_production_environment({"BA_RUNTIME_ROLE": "zip-worker", "DEBUG": "True"})


def _run_prod_import(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    process_env = os.environ.copy()
    process_env.update(env)
    process_env["PYTHONPATH"] = str(ROOT)
    return subprocess.run(  # noqa: S603 - fixed interpreter and local module
        [sys.executable, "-c", "import config.settings.prod"],
        cwd=ROOT,
        env=process_env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_prod_settings_module_fails_closed_on_invalid_environment() -> None:
    result = _run_prod_import({"DEBUG": "True"})

    assert result.returncode != 0
    assert "Production configuration is invalid" in result.stderr
    assert "DEBUG must be False" in result.stderr


def test_prod_settings_module_imports_with_valid_environment() -> None:
    result = _run_prod_import(_valid_env())

    assert result.returncode == 0, result.stderr
