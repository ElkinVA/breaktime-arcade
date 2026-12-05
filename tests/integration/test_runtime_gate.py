"""Runtime publication gate and nginx publication-boundary checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse

from apps.catalog.models import Game, GameVersion, Genre

HASH = "a" * 64
ROOT = Path(__file__).resolve().parents[2]


def _game(
    status: str = Game.STATUS_PUBLISHED,
    *,
    host_label: str = "gate-game",
    technical_id: str = "gate_game",
) -> tuple[Game, GameVersion]:
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=host_label,
        slug=technical_id,
        primary_genre=Genre.objects.create(code=f"gate-genre-{technical_id}"),
        status=status,
    )
    version = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="1" * 64,
        runtime_hash=HASH,
        sdk_version="1.1.0",
        size_bytes=100,
        manifest={},
        supported_languages=["en"],
    )
    game.current_version = version
    game.save(update_fields=["current_version"])
    return game, version


def _gate(
    client: Client,
    *,
    host: str = "gate-game.games.test",
    uri: str = f"/v/{HASH}/index.html",
    header: str = "1",
) -> int:
    return client.get(
        reverse("runtime_gate"),
        HTTP_X_INTERNAL_RUNTIME_GATE=header,
        HTTP_X_ORIGINAL_HOST=host,
        HTTP_X_ORIGINAL_URI=uri,
    ).status_code


@pytest.mark.django_db
def test_runtime_gate_allows_only_current_published_version() -> None:
    game, _version = _game()
    client = Client()
    assert _gate(client) == 204
    assert _gate(client, uri=f"/v/{'b' * 64}/index.html") == 403
    assert _gate(client, uri=f"/v/{HASH[:12]}/index.html") == 404
    assert _gate(client, uri=f"/v/{HASH}/nested/asset.js") == 204
    assert _gate(client, uri=f"/v/{HASH}/../{'b' * 64}/index.html") == 403
    assert _gate(client, uri=f"/v/{HASH}/%2e%2e/{'b' * 64}/index.html") == 403
    assert _gate(client, uri=f"/v/{HASH}/%2f{'b' * 64}/index.html") == 403
    assert _gate(client, uri=f"/v/{HASH}\\..\\{'b' * 64}/index.html") == 403

    game.status = Game.STATUS_HIDDEN
    game.save(update_fields=["status"])
    assert _gate(client) == 403


@pytest.mark.django_db
def test_runtime_gate_matches_full_domain_host_label() -> None:
    _game(host_label="probe.games.test", technical_id="probe")
    client = Client()
    assert _gate(client, host="probe.games.test") == 204
    assert _gate(client, host="probe.other.test") == 403


@pytest.mark.django_db
def test_runtime_gate_rejects_non_internal_and_malformed_requests() -> None:
    _game()
    client = Client()
    assert _gate(client, header="") == 403
    assert _gate(client, host="portal.test") == 403
    assert _gate(client, uri="/not-a-runtime") == 404


def test_nginx_requires_the_runtime_gate_and_redacts_private_paths() -> None:
    for name in ("dev.conf", "e2e.conf"):
        config = (ROOT / "infra" / "nginx" / name).read_text(encoding="utf-8")
        assert "auth_request /_runtime_gate;" in config
        assert 'location ~ "^/v/(?<vhash>[0-9a-f]{64})/(?<vpath>.+)$" {' in config
        assert "location = /_runtime_gate" in config
        assert "proxy_pass http://django/internal/runtime-gate;" in config
        assert "X-Internal-Runtime-Gate" in config
        assert "X-Original-URI $request_uri;" in config
        assert "log_format ba_runtime" in config
        assert '"uri":"[redacted]"' in config
        portal = config.split("server_name portal.test;", 1)[1].split("server {", 1)[0]
        assert "location ~* ^/(candidate|draft)-runtime {" in portal
        assert config.count("location ~* ^/(candidate|draft)-runtime {") == 2
        for path in ("/candidate-runtime/", "/draft-runtime/"):
            block = portal.split(f"location ^~ {path} {{", 1)[1].split("}", 1)[0]
            assert "return 404;" in block
            assert "access_log /dev/stdout ba_runtime;" in block
        candidate = config.rsplit("location ^~ /candidate-runtime/ {", 1)[1].split("}", 1)[0]
        draft = config.rsplit("location ^~ /draft-runtime/ {", 1)[1].split("}", 1)[0]
        assert "proxy_pass http://django;" in candidate
        assert "proxy_pass http://django;" in draft
        assert "access_log /dev/stdout ba_runtime;" in candidate
        assert "access_log /dev/stdout ba_runtime;" in draft


def test_gunicorn_access_log_redacts_the_request_path() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--access-logformat" in dockerfile
    assert "[redacted]" in dockerfile
    assert "x-request-id" in dockerfile
