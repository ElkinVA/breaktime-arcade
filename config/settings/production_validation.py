"""Strict validation of the production environment contract.

``config.settings.prod`` calls :func:`validate_production_environment` at
import time. Missing or dangerous values stop the process with one actionable
list instead of silently falling back to development defaults. Staging opts out
through ``BA_SETTINGS_PROFILE=staging``; the deliberately secretless ZIP worker
opts out through ``BA_RUNTIME_ROLE=zip-worker`` (DEBUG is still checked).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured

LOCAL_HOSTS = frozenset({"127.0.0.1", "::1"})
PLACEHOLDER_SUFFIXES = (".test", ".example.com", ".invalid")
WEAK_PASSWORDS = frozenset({"ba", "postgres", "password", "changeme", "change-me"})


def _truthy(value: object) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _items(value: object) -> list[str]:
    return [item.strip() for item in str(value or "").split(",") if item.strip()]


def _is_placeholder_host(host: str) -> bool:
    lowered = host.strip().lower().strip("[]")
    return (
        lowered.endswith(PLACEHOLDER_SUFFIXES)
        or "example" in lowered
        or "<" in lowered
        or ">" in lowered
    )


def _require(problems: list[str], environ: Mapping[str, str], key: str) -> str:
    value = str(environ.get(key, "")).strip()
    if not value:
        problems.append(f"{key} is required")
    return value


def _validate_secret(problems: list[str], value: str) -> None:
    lowered = value.strip().lower()
    if len(value.strip()) < 50:
        problems.append("DJANGO_SECRET_KEY must be at least 50 characters")
    if lowered.startswith(
        ("django-insecure-", "change", "replace", "<", "ci-only", "dev-only", "test")
    ):
        problems.append("DJANGO_SECRET_KEY still looks like a placeholder")


def _validate_password(problems: list[str], key: str, value: str) -> None:
    lowered = value.strip().lower()
    if len(value.strip()) < 12:
        problems.append(f"{key} must be at least 12 characters")
    if lowered in WEAK_PASSWORDS or lowered.startswith(("change", "replace", "<")):
        problems.append(f"{key} is a default or placeholder password")


def _validate_database(problems: list[str], raw: str) -> None:
    if not raw:
        return
    parsed = urlparse(raw)
    if parsed.scheme not in {"postgres", "postgresql"}:
        problems.append("DATABASE_URL must use the postgres:// scheme")
    if not parsed.username or not parsed.hostname:
        problems.append("DATABASE_URL must contain a user and host")
    if not parsed.password:
        problems.append("DATABASE_URL must contain a password")
    else:
        _validate_password(problems, "DATABASE_URL password", parsed.password)
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        problems.append("DATABASE_URL port is invalid")


def _validate_redis(problems: list[str], key: str, value: str) -> None:
    if not value:
        return
    parsed = urlparse(value)
    if parsed.scheme not in {"redis", "rediss"}:
        problems.append(f"{key} must use the redis:// or rediss:// scheme")
    if not parsed.hostname:
        problems.append(f"{key} must contain a host")


def _validate_origins(problems: list[str], environ: Mapping[str, str], check_mode: bool) -> str:
    portal = str(environ.get("PORTAL_ORIGIN", "")).strip()
    if not portal:
        problems.append("PORTAL_ORIGIN is required")
    else:
        parsed = urlparse(portal)
        if parsed.scheme != "https":
            problems.append("PORTAL_ORIGIN must use https://")
        if not parsed.hostname:
            problems.append("PORTAL_ORIGIN must contain a host")
        elif not check_mode and (
            parsed.hostname.lower() in LOCAL_HOSTS or _is_placeholder_host(parsed.hostname)
        ):
            problems.append("PORTAL_ORIGIN must be a real production origin")

    origins = _items(environ.get("CSRF_TRUSTED_ORIGINS"))
    if not origins:
        problems.append("CSRF_TRUSTED_ORIGINS is required")
    for origin in origins:
        parsed_origin = urlparse(origin)
        if parsed_origin.scheme != "https":
            problems.append(f"CSRF_TRUSTED_ORIGINS entry must use https://: {origin}")
        elif not check_mode and (
            (parsed_origin.hostname or "").lower() in LOCAL_HOSTS
            or _is_placeholder_host(parsed_origin.hostname or "")
        ):
            problems.append(f"CSRF_TRUSTED_ORIGINS entry is not a production origin: {origin}")
    if portal and portal not in origins:
        problems.append("CSRF_TRUSTED_ORIGINS must include PORTAL_ORIGIN")
    return portal


def _validate_hosts(problems: list[str], environ: Mapping[str, str], check_mode: bool) -> None:
    hosts = _items(environ.get("DJANGO_ALLOWED_HOSTS"))
    if not hosts:
        problems.append("DJANGO_ALLOWED_HOSTS is required")
        return
    if "*" in hosts:
        problems.append("DJANGO_ALLOWED_HOSTS must not contain a wildcard host")
    if not check_mode:
        bad = [
            host
            for host in hosts
            if host.lower() in {"localhost", "testserver"} or _is_placeholder_host(host)
        ]
        if bad:
            problems.append(f"DJANGO_ALLOWED_HOSTS contains development hosts: {', '.join(bad)}")
        public = [
            host
            for host in hosts
            if host.lower() not in LOCAL_HOSTS
            and host.lower() not in {"localhost", "testserver"}
            and not _is_placeholder_host(host)
        ]
        if not public:
            problems.append("DJANGO_ALLOWED_HOSTS must contain at least one production host")


def _validate_domains(problems: list[str], environ: Mapping[str, str], check_mode: bool) -> None:
    games_domain = _require(problems, environ, "GAMES_DOMAIN")
    if games_domain:
        if any(char in games_domain for char in "/: ") or "://" in games_domain:
            problems.append("GAMES_DOMAIN must be a bare host name")
        if not check_mode and _is_placeholder_host(games_domain):
            problems.append("GAMES_DOMAIN must be a real production host name")

    frame_src = _require(problems, environ, "BA_GAMES_FRAME_SRC")
    if frame_src:
        if not frame_src.startswith("https://"):
            problems.append("BA_GAMES_FRAME_SRC must use https://")
        if games_domain and games_domain not in frame_src:
            problems.append("BA_GAMES_FRAME_SRC must include GAMES_DOMAIN")


def _validate_email(problems: list[str], environ: Mapping[str, str], check_mode: bool) -> None:
    host = _require(problems, environ, "EMAIL_HOST")
    if host and not check_mode and _is_placeholder_host(host):
        problems.append("EMAIL_HOST must be a real production host")
    sender = _require(problems, environ, "DEFAULT_FROM_EMAIL")
    if sender:
        if "@" not in sender:
            problems.append("DEFAULT_FROM_EMAIL must be an email address")
        elif not check_mode and _is_placeholder_host(sender.rsplit("@", 1)[-1]):
            problems.append("DEFAULT_FROM_EMAIL must use a real production domain")
    raw_port = str(environ.get("EMAIL_PORT", "587")).strip()
    try:
        port = int(raw_port)
    except ValueError:
        problems.append("EMAIL_PORT must be a number")
    else:
        if not 1 <= port <= 65535:
            problems.append("EMAIL_PORT is out of range")


def _validate_proxy_trust(problems: list[str], environ: Mapping[str, str]) -> None:
    subnet_raw = _require(problems, environ, "PROXY_SUBNET")
    trusted_raw = _require(problems, environ, "TRUSTED_PROXY_IPS")
    subnet: ipaddress.IPv4Network | ipaddress.IPv6Network | None = None
    if subnet_raw:
        try:
            subnet = ipaddress.ip_network(subnet_raw, strict=False)
        except ValueError:
            problems.append("PROXY_SUBNET must be a valid network")
        else:
            min_prefix = 24 if subnet.version == 4 else 120
            if not subnet.is_private:
                problems.append("PROXY_SUBNET must be a private network")
            if subnet.prefixlen < min_prefix:
                problems.append(f"PROXY_SUBNET is too broad; use /{min_prefix} or narrower")

    trusted = _items(trusted_raw)
    if trusted_raw and len(trusted) != 1:
        problems.append("TRUSTED_PROXY_IPS must contain exactly one proxy network")
    if trusted and subnet is not None:
        try:
            network = ipaddress.ip_network(trusted[0], strict=False)
        except ValueError:
            problems.append("TRUSTED_PROXY_IPS must be a valid network")
        else:
            if network != subnet:
                problems.append("TRUSTED_PROXY_IPS must match PROXY_SUBNET exactly")
            if not network.is_private:
                problems.append("TRUSTED_PROXY_IPS must be a private network")


def validate_production_environment(environ: Mapping[str, str]) -> None:
    """Raise ``ImproperlyConfigured`` with every production contract problem."""
    problems: list[str] = []
    check_mode = _truthy(environ.get("BA_CONFIG_CHECK"))

    if _truthy(environ.get("DEBUG")):
        problems.append("DEBUG must be False in production")

    # The ZIP worker parses untrusted archives and intentionally receives no
    # database, mail or storage secrets. It may import settings without them.
    if environ.get("BA_RUNTIME_ROLE") == "zip-worker":
        if problems:
            raise ImproperlyConfigured(
                "Production configuration is invalid:\n- " + "\n- ".join(problems)
            )
        return

    secret = _require(problems, environ, "DJANGO_SECRET_KEY")
    if secret:
        _validate_secret(problems, secret)

    _validate_hosts(problems, environ, check_mode)
    _validate_origins(problems, environ, check_mode)
    _validate_domains(problems, environ, check_mode)
    _validate_email(problems, environ, check_mode)

    database_url = _require(problems, environ, "DATABASE_URL")
    if database_url:
        _validate_database(problems, database_url)
    for key in ("POSTGRES_DB", "POSTGRES_USER"):
        _require(problems, environ, key)
    postgres_password = _require(problems, environ, "POSTGRES_PASSWORD")
    if postgres_password:
        _validate_password(problems, "POSTGRES_PASSWORD", postgres_password)

    for key in (
        "REDIS_CACHE_URL",
        "REDIS_BROKER_URL",
        "CELERY_BROKER_URL",
        "REDIS_THROTTLE_URL",
        "CELERY_ZIP_BROKER_URL",
    ):
        value = _require(problems, environ, key)
        if value:
            _validate_redis(problems, key, value)

    _validate_proxy_trust(problems, environ)

    if problems:
        raise ImproperlyConfigured(
            "Production configuration is invalid:\n- " + "\n- ".join(problems)
        )


__all__ = ["validate_production_environment"]
