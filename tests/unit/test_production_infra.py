"""Production compose/nginx contract (infra/ARCADE-PRODUCTION-COMPOSE-NGINX-001)."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]


class _Loader(yaml.SafeLoader):
    """SafeLoader with the Compose merge tags used by compose.prod.yml."""


def _override(loader: yaml.Loader, node: yaml.Node) -> Any:
    return loader.construct_sequence(node, deep=True)


_Loader.add_constructor("!override", _override)
_Loader.add_constructor("!reset", _override)


def _load(name: str) -> dict[str, Any]:
    return yaml.load((ROOT / name).read_text(encoding="utf-8"), Loader=_Loader) or {}


def _renderer_module() -> Any:
    path = ROOT / "infra/scripts/render_prod_nginx.py"
    spec = importlib.util.spec_from_file_location("render_prod_nginx", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_RENDER_ENV = {
    "PROD_DOMAIN": "portal.example.com",
    "GAMES_DOMAIN": "games.example.com",
    "PORTAL_ORIGIN": "https://portal.example.com",
    "SSL_CERT": "/etc/nginx/certs/portal/fullchain.pem",
    "SSL_KEY": "/etc/nginx/certs/portal/privkey.pem",
    "GAMES_SSL_CERT": "/etc/nginx/certs/games/fullchain.pem",
    "GAMES_SSL_KEY": "/etc/nginx/certs/games/privkey.pem",
}


def test_base_services_share_the_environment_file_variable() -> None:
    base = _load("compose.yml")

    for name in ("web", "worker", "beat", "backup", "restore-check"):
        assert base["services"][name]["env_file"] == ["${APP_ENV_FILE:-.env}"]


def test_production_overlay_switches_app_services_to_prod_settings() -> None:
    prod = _load("compose.prod.yml")

    for name in ("web", "worker", "beat", "backup", "restore-check"):
        environment = prod["services"][name]["environment"]
        assert environment["DJANGO_SETTINGS_MODULE"] == "config.settings.prod"
        assert environment["DEBUG"] == "False"
    assert prod["services"]["web"]["healthcheck"]["test"][-1].endswith("/readyz")


def test_production_overlay_has_no_dev_services_or_secrets() -> None:
    raw = (ROOT / "compose.prod.yml").read_text(encoding="utf-8")
    services = _load("compose.prod.yml")["services"]

    assert "mailpit" not in services
    for secret_name in (
        "DJANGO_SECRET_KEY",
        "POSTGRES_PASSWORD",
        "EMAIL_PASSWORD",
        "S3_SECRET_KEY",
        "BACKUP_PASSPHRASE",
    ):
        assert secret_name not in raw


def test_postgres_and_redis_never_publish_ports() -> None:
    base = _load("compose.yml")
    prod = _load("compose.prod.yml")

    for name in ("db", "redis-cache", "redis-broker", "redis-zip", "redis-throttle"):
        assert "ports" not in base["services"][name]
        assert "ports" not in prod["services"].get(name, {})
    for name in ("web", "worker", "beat", "zip-worker", "browser-autotest"):
        assert "ports" not in base["services"][name]


def test_nginx_is_pinned_published_and_off_the_database_network() -> None:
    prod = _load("compose.prod.yml")
    nginx = prod["services"]["nginx"]

    assert "@sha256:" in nginx["image"]
    assert nginx["ports"] == [
        "${PROD_HTTP_PORT:-80}:8080",
        "${PROD_HTTPS_PORT:-443}:8443",
    ]
    assert nginx["networks"] == ["edge", "proxy", "autotestnet"]
    assert "internal" not in nginx["networks"]
    assert prod["networks"]["proxy"]["internal"] is True
    assert (
        "${PROXY_SUBNET:?PROXY_SUBNET is required}"
        in (prod["networks"]["proxy"]["ipam"]["config"][0]["subnet"])
    )


def test_nginx_healthcheck_checks_both_listeners_and_real_https() -> None:
    healthcheck = _load("compose.prod.yml")["services"]["nginx"]["healthcheck"]
    command = healthcheck["test"][1]

    assert "127.0.0.1 8080" in command
    assert "127.0.0.1 8443" in command
    assert "https://${PROD_DOMAIN}:8443/healthz" in command


def test_production_database_image_is_digest_pinned() -> None:
    image = _load("compose.prod.yml")["services"]["db"]["image"]

    assert image.startswith("postgres:18@sha256:")


def test_nginx_template_is_production_hardened() -> None:
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")

    assert "server_tokens off;" in template
    assert "client_max_body_size 30m;" in template
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in template
    assert "proxy_set_header X-Forwarded-Proto https;" in template
    assert "error_page 500 502 503 504 @service_unavailable;" in template
    assert "Strict-Transport-Security" in template
    assert "X-Content-Type-Options nosniff" in template
    assert "frame-ancestors ${PORTAL_ORIGIN}" in template
    assert "listen 8080" in template
    assert "listen 8443 ssl" in template
    assert "return 308 https://$host$request_uri;" in template


def test_nginx_renderer_substitutes_only_placeholders() -> None:
    renderer = _renderer_module()
    template = (ROOT / "infra/nginx/prod.conf.j2").read_text(encoding="utf-8")

    rendered = renderer.render(template, dict(_RENDER_ENV))

    assert "${" not in rendered
    assert "$host" in rendered
    assert "portal.example.com 127.0.0.1" in rendered
    assert r"games\.example\.com" in rendered
    assert "frame-ancestors https://portal.example.com;" in rendered


def test_nginx_renderer_fails_on_missing_variable() -> None:
    renderer = _renderer_module()
    env = dict(_RENDER_ENV)
    env.pop("SSL_KEY")

    with pytest.raises(SystemExit) as error:
        renderer.render("ssl_certificate_key ${SSL_KEY};", env)
    assert "SSL_KEY" in str(error.value)


def test_production_script_has_required_lifecycle_commands() -> None:
    script = (ROOT / "infra/scripts/production.sh").read_text(encoding="utf-8")

    for command in ("config)", "check-nginx)", "check-env)", "up)", "down)"):
        assert command in script
    assert 'COMPOSE=(docker compose -p "$PROJECT"' in script
    assert 'PROJECT="ba-prod"' in script
    assert re.search(r'--env-file "\$ENV_FILE"', script)
