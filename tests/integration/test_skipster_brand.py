"""Skipster home, local assets and published theme overrides."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.test import Client
from PIL import Image

from apps.theme.models import ThemeTokenSet
from apps.theme.services.compiler import compile_theme_css, compute_theme_hash, get_active_theme_css

STATIC = Path(__file__).resolve().parents[2] / "static"


@pytest.mark.django_db
@pytest.mark.parametrize("language", ["en", "ru"])
def test_local_identity_and_responsive_hero(anon_client: Client, language: str) -> None:
    response = anon_client.get(f"/{language}/")
    assert response.status_code == 200
    html = response.content.decode()
    assert 'rel="icon" type="image/svg+xml"' in html
    assert "brand/skipster.svg" in html
    assert "brand/fonts/onest-latin.woff2" in html
    assert ("brand/fonts/onest-cyrillic.woff2" in html) == (language == "ru")
    assert 'fetchpriority="high"' in html
    assert "skip-512.webp 512w" in html
    assert "skip-1024.webp 1024w" in html
    assert f'href="/{language}/games/"' in html


def test_brand_assets_shipped_with_the_site() -> None:
    brand = STATIC / "brand"
    for subset in ("latin", "latin-ext", "cyrillic"):
        assert (brand / "fonts" / f"onest-{subset}.woff2").read_bytes()[:4] == b"wOF2"
    assert (brand / "fonts" / "OFL.txt").is_file()
    for name in ("skipster", "rush"):
        assert (brand / f"{name}.svg").is_file()
    for width, budget in ((512, 64), (1024, 150)):
        src = brand / f"skip-{width}.webp"
        assert src.stat().st_size <= budget * 1024
        with Image.open(src) as hero:
            assert hero.width == width
            assert hero.mode == "RGBA"


@pytest.mark.django_db
def test_theme_endpoint_follows_default_and_published_palettes(anon_client: Client) -> None:
    ThemeTokenSet.objects.update(is_active=False)
    css = (STATIC / "src/css/tokens.css").read_text(encoding="utf-8")
    initial = compute_theme_hash(css)
    assert get_active_theme_css() == (initial, css)
    response = anon_client.get(f"/theme-{initial}.css")
    assert response.status_code == 200
    assert response.content.decode() == css
    assert "immutable" in response["Cache-Control"]

    tokens = {"--ba-accent": "#123456"}
    published = compile_theme_css(tokens)
    digest = compute_theme_hash(published)
    ThemeTokenSet.objects.create(tokens=tokens, hash=digest, is_active=True)
    assert get_active_theme_css() == (digest, published)
    assert anon_client.get(f"/theme-{digest}.css").content.decode() == published
    assert anon_client.get(f"/theme-{initial}.css").status_code == 404
