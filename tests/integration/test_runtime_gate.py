"""Runtime publication gate and nginx publication-boundary checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse

from apps.catalog.models import Game, GameVersion, Genre

HASH = "a" * 64
OTHER_HASH = "b" * 64
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _games_domain(settings) -> None:
    """Keep host-boundary tests independent of the developer's shell env."""
    settings.GAMES_DOMAIN = "games.test"


def _game(
    status: str = Game.STATUS_PUBLISHED,
    *,
    host_label: str = "gate-game",
    technical_id: str = "gate_game",
    runtime_hash: str = HASH,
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
        runtime_hash=runtime_hash,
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
    assert _gate(client, uri=f"/v/{HASH}//index.html") == 403
    assert _gate(client, uri=f"/v/{HASH}/%00/index.html") == 403
    assert _gate(client, uri=f"/v/{HASH}/index.html?next=/v/{'b' * 64}/") == 204
    assert _gate(client, uri=f"/v/{HASH.upper()}/index.html") == 404

    game.status = Game.STATUS_HIDDEN
    game.save(update_fields=["status"])
    assert _gate(client) == 403


@pytest.mark.parametrize(
    "status",
    [Game.STATUS_DRAFT, Game.STATUS_REVIEW, Game.STATUS_HIDDEN, Game.STATUS_ARCHIVED],
)
@pytest.mark.django_db
def test_runtime_gate_rejects_every_non_published_status(status: str) -> None:
    _game(status=status)
    assert _gate(Client()) == 403


@pytest.mark.django_db
def test_runtime_gate_matches_full_domain_host_label() -> None:
    _game(host_label="probe.games.test", technical_id="probe")
    client = Client()
    assert _gate(client, host="probe.games.test") == 204
    assert _gate(client, host="probe.other.test") == 403


@pytest.mark.django_db
def test_runtime_gate_binds_the_host_to_the_games_domain() -> None:
    _game()
    client = Client()
    assert _gate(client, host="GATE-GAME.GAMES.TEST") == 204
    assert _gate(client, host="gate-game.games.test.") == 204
    assert _gate(client, host="gate-game.evil.test") == 403
    assert _gate(client, host="evil.gate-game.games.test") == 403
    assert _gate(client, host="gate-game.games.test:8443") == 403
    assert _gate(client, host="preview.games.test") == 403
    assert _gate(client, host="") == 403
    # Forwarded headers are not consulted; nginx overwrites the original host.
    response = client.get(
        reverse("runtime_gate"),
        HTTP_X_INTERNAL_RUNTIME_GATE="1",
        HTTP_X_ORIGINAL_HOST="gate-game.games.test",
        HTTP_X_ORIGINAL_URI=f"/v/{HASH}/index.html",
        HTTP_X_FORWARDED_HOST="evil.test",
        HTTP_X_FORWARDED_SERVER="evil.test",
    )
    assert response.status_code == 204


@pytest.mark.django_db
def test_runtime_gate_prefers_the_exact_full_domain_host_label() -> None:
    _game(host_label="probe", technical_id="probe_label", runtime_hash=HASH)
    _game(
        host_label="probe.games.test",
        technical_id="probe_full",
        runtime_hash=OTHER_HASH,
    )
    client = Client()

    assert _gate(client, host="probe.games.test", uri=f"/v/{OTHER_HASH}/index.html") == 204
    assert _gate(client, host="probe.games.test", uri=f"/v/{HASH}/index.html") == 403


@pytest.mark.django_db
def test_runtime_gate_fails_closed_without_games_domain(settings) -> None:
    _game()
    settings.GAMES_DOMAIN = ""
    assert _gate(Client()) == 403


@pytest.mark.django_db
def test_runtime_gate_rejects_non_internal_and_malformed_requests() -> None:
    _game()
    client = Client()
    assert _gate(client, header="") == 403
    assert _gate(client, header="true") == 403
    assert _gate(client, host="portal.test") == 403
    assert _gate(client, uri="/not-a-runtime") == 404
    assert _gate(client, uri="") == 404
    response = client.post(
        reverse("runtime_gate"),
        HTTP_X_INTERNAL_RUNTIME_GATE="1",
        HTTP_X_ORIGINAL_HOST="gate-game.games.test",
        HTTP_X_ORIGINAL_URI=f"/v/{HASH}/index.html",
    )
    assert response.status_code == 405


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


def test_nginx_gate_is_internal_and_overwrites_origin_headers() -> None:
    for name in ("dev.conf", "e2e.conf", "staging.conf.j2", "prod.conf.j2"):
        config = (ROOT / "infra" / "nginx" / name).read_text(encoding="utf-8")
        gate_blocks = config.split("location = /_runtime_gate {")[1:]
        assert gate_blocks, name
        assert any("internal;" in block.split("}", 1)[0] for block in gate_blocks), name
        assert "proxy_set_header X-Original-Host $host;" in config, name
        assert "proxy_set_header X-Original-URI $request_uri;" in config, name
        assert 'proxy_set_header X-Internal-Runtime-Gate "1";' in config, name
        assert "location ^~ /internal/ {" in config, name
        internal_portal = config.split("location ^~ /internal/ {", 1)[1].split("}", 1)[0]
        assert "return 404;" in internal_portal, name


def test_gunicorn_access_log_redacts_the_request_path() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--access-logformat" in dockerfile
    assert "[redacted]" in dockerfile
    assert "x-request-id" in dockerfile
