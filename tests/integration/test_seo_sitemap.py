from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.conf import settings
from django.test import Client
from django.utils import timezone

from apps.catalog.models import Game, GameTranslation, Genre, GenreTranslation
from apps.content.models import ContentPage, ContentPageTranslation
from apps.i18n.models import Language
from apps.i18n.services.language_registry import invalidate_language_cache


@pytest.fixture(autouse=True)
def _fresh_language_cache() -> Iterator[None]:
    """Sitemap/middleware must not see a language list cached by another test."""
    invalidate_language_cache()
    yield
    invalidate_language_cache()


def _origin() -> str:
    return settings.PORTAL_ORIGIN.rstrip("/")


def _genre(code: str, slugs: dict[str, str]) -> Genre:
    genre = Genre.objects.create(code=code)
    for language_code, slug in slugs.items():
        GenreTranslation.objects.create(
            genre=genre,
            language=Language.objects.get(code=language_code),
            name=f"{code}-{language_code}",
            slug=slug,
        )
    return genre


def _game(
    *,
    technical_id: str,
    slug: str,
    genre: Genre,
    status: str = Game.STATUS_PUBLISHED,
    translation_slugs: dict[str, str] | None = None,
) -> Game:
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=slug,
        primary_genre=genre,
        status=status,
        published_at=timezone.now() if status == Game.STATUS_PUBLISHED else None,
    )
    for language_code, translation_slug in (translation_slugs or {}).items():
        GameTranslation.objects.create(
            game=game,
            language=Language.objects.get(code=language_code),
            name=f"{technical_id} {language_code}",
            slug=translation_slug,
            short_description=f"Short {language_code}",
            description=f"Description {language_code}",
        )
    return game


def _mark_ready(*codes: str) -> None:
    Language.objects.filter(code__in=codes).update(
        is_active=True,
        ui_ready_at=timezone.now(),
    )
    invalidate_language_cache()


@pytest.mark.django_db
def test_sitemap_index_lists_one_entry_per_ready_language() -> None:
    Language.objects.create(code="it", name="Italiano", sort_order=90, is_active=True)
    _mark_ready("it")
    Language.objects.filter(code="fr").update(is_active=False)
    invalidate_language_cache()

    response = Client().get("/sitemap.xml")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/xml")
    body = response.content.decode()
    assert body.count("<sitemap>") == 2
    assert f"<loc>{_origin()}/en/sitemap.xml</loc>" in body
    assert f"<loc>{_origin()}/it/sitemap.xml</loc>" in body
    for code in ("de", "nl", "ru", "es", "fr"):
        assert f"{_origin()}/{code}/sitemap.xml" not in body


@pytest.mark.django_db
def test_language_sitemap_lists_localized_urls_for_published_games_only() -> None:
    _mark_ready("de")
    genre = _genre("puzzle", {"en": "puzzle-en", "de": "puzzle-de"})
    _game(
        technical_id="published_game",
        slug="published-game",
        genre=genre,
        translation_slugs={"en": "published-game-en", "de": "published-game-de"},
    )
    _game(
        technical_id="draft_game",
        slug="draft-game",
        genre=genre,
        status=Game.STATUS_DRAFT,
        translation_slugs={"en": "draft-game-en", "de": "draft-game-de"},
    )
    _game(
        technical_id="hidden_game",
        slug="hidden-game",
        genre=genre,
        status=Game.STATUS_HIDDEN,
        translation_slugs={"en": "hidden-game-en", "de": "hidden-game-de"},
    )
    _game(
        technical_id="archived_game",
        slug="archived-game",
        genre=genre,
        status=Game.STATUS_ARCHIVED,
        translation_slugs={"en": "archived-game-en", "de": "archived-game-de"},
    )
    client = Client()

    english = client.get("/en/sitemap.xml")

    assert english.status_code == 200
    assert english["Content-Type"].startswith("application/xml")
    english_body = english.content.decode()
    assert f"<loc>{_origin()}/en/</loc>" in english_body
    assert f"<loc>{_origin()}/en/games/</loc>" in english_body
    assert f"<loc>{_origin()}/en/games/published-game-en/</loc>" in english_body
    assert f"<loc>{_origin()}/en/genres/puzzle-en/</loc>" in english_body
    assert "published-game/" not in english_body
    assert "draft-game" not in english_body
    assert "hidden-game" not in english_body
    assert "archived-game" not in english_body

    german = client.get("/de/sitemap.xml")

    assert german.status_code == 200
    german_body = german.content.decode()
    assert f"<loc>{_origin()}/de/games/published-game-de/</loc>" in german_body
    assert f"<loc>{_origin()}/de/genres/puzzle-de/</loc>" in german_body
    assert "published-game-en/" not in german_body


@pytest.mark.django_db
def test_language_sitemap_includes_only_published_pages_translated_to_that_language() -> None:
    _mark_ready("de")
    published = ContentPage.objects.create(slug="about-sitemap", is_published=True)
    ContentPageTranslation.objects.create(
        page=published,
        language=Language.objects.get(code="en"),
        title="About",
        body="<p>About</p>",
    )
    ContentPage.objects.create(slug="draft-sitemap", is_published=False)
    empty = ContentPage.objects.create(slug="empty-sitemap", is_published=True)
    ContentPageTranslation.objects.create(
        page=empty,
        language=Language.objects.get(code="en"),
        title="Empty",
        body="",
    )
    client = Client()

    english = client.get("/en/sitemap.xml").content.decode()
    german = client.get("/de/sitemap.xml").content.decode()

    assert f"<loc>{_origin()}/en/pages/about-sitemap/</loc>" in english
    assert "draft-sitemap" not in english
    assert "empty-sitemap" not in english
    # The English fallback rendering still exists, but it is not indexed as a
    # German translation.
    assert "about-sitemap" not in german


@pytest.mark.django_db
def test_language_sitemap_is_not_served_for_inactive_or_not_ready_language() -> None:
    Language.objects.filter(code="fr").update(is_active=False)
    Language.objects.filter(code="de").update(is_active=True, ui_ready_at=None)
    invalidate_language_cache()

    assert Client().get("/fr/sitemap.xml").status_code == 404
    assert Client().get("/de/sitemap.xml").status_code == 404


@pytest.mark.django_db
def test_empty_genre_is_absent_from_sitemap() -> None:
    empty = _genre("empty", {"en": "empty-en"})
    published = _genre("filled", {"en": "filled-en"})
    _game(technical_id="filled_game", slug="filled-game", genre=published)

    body = Client().get("/en/sitemap.xml").content.decode()

    assert f"<loc>{_origin()}/en/genres/filled-en/</loc>" in body
    assert f"<loc>{_origin()}/en/genres/empty-en/</loc>" not in body
    assert empty.code not in body


@pytest.mark.django_db
def test_robots_txt_disallows_only_staff_routes_and_references_sitemap() -> None:
    response = Client().get("/robots.txt")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    body = response.content.decode()
    assert "User-agent: *" in body
    assert "Disallow: /crm/" in body
    assert "Disallow: /account/" not in body
    assert "Disallow: /*/account/" not in body
    assert "Disallow: /*/games/*/play/" not in body
    assert f"Sitemap: {_origin()}/sitemap.xml" in body


@pytest.mark.django_db
def test_ready_interface_does_not_index_untranslated_games_or_genres() -> None:
    _mark_ready("de")
    genre = _genre("solo", {"en": "solo-games"})
    game = _game(
        technical_id="only_en",
        slug="only-en",
        genre=genre,
        translation_slugs={"en": "only-english"},
    )
    client = Client()
    for path in ("games/only-english/", "genres/solo-games/"):
        english = client.get(f"/en/{path}")
        fallback = client.get(f"/de/{path}")
        assert english.status_code == fallback.status_code == 200
        assert 'hreflang="de"' not in english.content.decode()
        assert 'content="noindex,follow"' in fallback.content.decode()
        assert fallback.context_data["seo"].canonical_url == f"{_origin()}/en/{path}"
        assert f"/de/{path}" not in client.get("/de/sitemap.xml").content.decode()
        assert f"/en/{path}" in client.get("/en/sitemap.xml").content.decode()

    translation = GameTranslation.objects.create(
        game=game,
        language=Language.objects.get(code="de"),
        name="Spiel",
        slug="spiel",
        short_description="   ",
    )
    assert "/de/games/spiel/" not in client.get("/de/sitemap.xml").content.decode()
    translation.short_description = "Ein Spiel"
    translation.save()
    assert "/de/games/spiel/" in client.get("/de/sitemap.xml").content.decode()
    de = client.get("/de/games/spiel/").content.decode()
    assert 'content="noindex,follow"' not in de
    assert f'hreflang="en" href="{_origin()}/en/games/only-english/"' in de
    en = client.get("/en/games/only-english/").content.decode()
    assert f'hreflang="de" href="{_origin()}/de/games/spiel/"' in en
