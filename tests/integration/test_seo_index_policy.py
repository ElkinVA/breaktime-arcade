"""Owner-approved SEO index/noindex policy (OD-SEO-001)."""

from __future__ import annotations

import pytest
from django.conf import settings
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User, UserProfile
from apps.catalog.models import Game, GameTranslation, GameVersion, Genre, GenreTranslation
from apps.content.models import ContentPage, ContentPageTranslation
from apps.i18n.models import Language
from apps.i18n.services.language_registry import invalidate_language_cache


@pytest.fixture(autouse=True)
def _clear_language_cache() -> None:
    invalidate_language_cache()
    yield
    invalidate_language_cache()


def _genre(code: str = "policy", *, with_game: bool = True) -> Genre:
    genre = Genre.objects.create(code=code)
    GenreTranslation.objects.create(
        genre=genre,
        language=Language.objects.get(code="en"),
        name=code.title(),
        slug=f"{code}-en",
        description=f"{code} games",
    )
    return genre


def _game(*, technical_id: str = "policy_game", slug: str = "policy-game", genre: Genre) -> Game:
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=slug,
        primary_genre=genre,
        status=Game.STATUS_PUBLISHED,
        published_at=timezone.now(),
    )
    version = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="a" * 64,
        runtime_hash="b" * 64,
        sdk_version="1.1.0",
        size_bytes=1000,
        manifest={},
        supported_languages=["en"],
    )
    game.current_version = version
    game.save(update_fields=["current_version"])
    GameTranslation.objects.create(
        game=game,
        language=Language.objects.get(code="en"),
        name="Policy Game",
        slug=slug,
        short_description="Short",
        description="Description",
    )
    return game


def _assert_noindex(response) -> str:
    content = response.content.decode()
    assert 'content="noindex,follow"' in content
    return content


@pytest.mark.django_db
def test_clean_catalog_is_indexable_and_query_variants_are_noindex() -> None:
    genre = _genre()
    _game(genre=genre)
    client = Client()

    clean = client.get("/en/games/")
    assert clean.status_code == 200
    assert 'content="noindex,follow"' not in clean.content.decode()

    variants = (
        {"q": "x"},
        {"genre": genre.code},
        {"language": "en"},
        {"tag": "retro"},
        {"mobile": "1"},
        {"duration": "short"},
        {"sort": "old"},
        {"q": "x", "genre": genre.code},
        {"utm_source": "e2e"},
        {"page": "abc"},
        {"page": "6"},
    )
    for params in variants:
        response = client.get("/en/games/", params)
        assert response.status_code == 200, params
        content = _assert_noindex(response)
        assert 'rel="alternate"' not in content, params


@pytest.mark.django_db
def test_shallow_page_and_page_one_are_indexable_with_clean_canonical() -> None:
    genre = _genre(code="pages")
    _game(genre=genre)
    client = Client()
    origin = settings.PORTAL_ORIGIN.rstrip("/")

    page_one = client.get("/en/games/?page=1")
    assert 'content="noindex,follow"' not in page_one.content.decode()
    assert f'<link rel="canonical" href="{origin}/en/games/">' in page_one.content.decode()

    page_two = client.get("/en/games/?page=2")
    assert 'content="noindex,follow"' not in page_two.content.decode()


@pytest.mark.django_db
def test_empty_genre_is_noindex_and_content_genre_is_indexable_until_filtered() -> None:
    empty = _genre(code="empty", with_game=False)
    filled = _genre(code="filled")
    _game(genre=filled)

    empty_response = Client().get(f"/en/genres/{empty.translations.get().slug}/")
    assert empty_response.status_code == 200
    assert 'content="noindex,follow"' in empty_response.content.decode()

    filled_response = Client().get(f"/en/genres/{filled.translations.get().slug}/")
    assert filled_response.status_code == 200
    assert 'content="noindex,follow"' not in filled_response.content.decode()

    filtered = Client().get(
        f"/en/genres/{filled.translations.get().slug}/",
        {"sort": "old"},
    )
    assert filtered.status_code == 200
    content = _assert_noindex(filtered)
    assert 'rel="alternate"' not in content


@pytest.mark.django_db
def test_play_shell_account_and_auth_are_noindex() -> None:
    genre = _genre()
    game = _game(genre=genre)
    client = Client()

    play = client.get(f"/en/games/{game.slug}/play/")
    assert play.status_code == 200
    assert "noindex" in play["X-Robots-Tag"]

    login = client.get("/en/auth/login/")
    assert login.status_code == 200
    assert "noindex" in login["X-Robots-Tag"]

    user = User.objects.create_user(login="seo_user", password="correct horse battery staple")
    UserProfile.objects.create(
        user=user,
        nickname="SEO User",
        nickname_skeleton="seo user",
    )
    client.force_login(user)
    account = client.get("/en/account/")
    assert account.status_code == 200
    assert "noindex" in account["X-Robots-Tag"]


@pytest.mark.django_db
def test_non_ready_locale_canonicalizes_to_ready_locale_and_is_noindex() -> None:
    genre = _genre()
    game = _game(genre=genre)
    origin = settings.PORTAL_ORIGIN.rstrip("/")

    catalog = Client().get("/de/games/")
    assert catalog.status_code == 200
    catalog_body = _assert_noindex(catalog)
    assert f'<link rel="canonical" href="{origin}/en/games/">' in catalog_body
    assert 'hreflang="de"' not in catalog_body
    assert 'hreflang="en"' in catalog_body

    detail = Client().get(f"/de/games/{game.slug}/")
    assert detail.status_code == 200
    detail_body = _assert_noindex(detail)
    assert f'<link rel="canonical" href="{origin}/en/games/{game.slug}/">' in detail_body
    assert 'hreflang="de"' not in detail_body

    home = Client().get("/de/")
    assert home.status_code == 200
    home_body = _assert_noindex(home)
    assert f'<link rel="canonical" href="{origin}/en/">' in home_body

    genre = _genre(code="ready-fallback")
    _game(technical_id="ready_fallback_game", slug="ready-fallback-game", genre=genre)
    genre_page = Client().get(f"/de/genres/{genre.translations.get().slug}/")
    assert genre_page.status_code == 200
    genre_body = _assert_noindex(genre_page)
    assert (
        f'<link rel="canonical" href="{origin}/en/genres/{genre.translations.get().slug}/">'
        in genre_body
    )
    assert 'hreflang="de"' not in genre_body

    assert Client().get("/de/sitemap.xml").status_code == 404


@pytest.mark.django_db
def test_content_page_fallback_in_non_ready_locale_is_noindex_and_canonicalized() -> None:
    page = ContentPage.objects.create(slug="policy-content", is_published=True)
    ContentPageTranslation.objects.create(
        page=page,
        language=Language.objects.get(code="en"),
        title="Policy content",
        body="<p>Useful published content</p>",
    )
    origin = settings.PORTAL_ORIGIN.rstrip("/")

    response = Client().get("/de/pages/policy-content/")
    assert response.status_code == 200
    body = _assert_noindex(response)
    assert f'<link rel="canonical" href="{origin}/en/pages/policy-content/">' in body
    assert 'hreflang="de"' not in body


@pytest.mark.django_db
def test_robots_does_not_block_pages_that_must_expose_noindex() -> None:
    body = Client().get("/robots.txt").content.decode()

    assert "Disallow: /crm/" in body
    assert "Disallow: /account/" not in body
    assert "Disallow: /*/account/" not in body
    assert "Disallow: /*/games/*/play/" not in body


@pytest.mark.django_db
def test_ready_locale_sitemap_and_alternate_can_be_enabled() -> None:
    Language.objects.filter(code="de").update(is_active=True, ui_ready_at=timezone.now())
    invalidate_language_cache()
    genre = _genre()
    _game(genre=genre)
    origin = settings.PORTAL_ORIGIN.rstrip("/")

    sitemap = Client().get("/de/sitemap.xml")
    assert sitemap.status_code == 200
    assert f"<loc>{origin}/de/games/</loc>" in sitemap.content.decode()

    catalog = Client().get("/de/games/")
    assert catalog.status_code == 200
    assert 'content="noindex,follow"' not in catalog.content.decode()
    assert 'hreflang="de"' in catalog.content.decode()


@pytest.mark.django_db
def test_leaderboard_is_reachable_but_not_indexed() -> None:
    game = _game(genre=_genre())
    response = Client().get(f"/en/games/{game.slug}/leaderboard/")
    assert response.status_code == 200
    assert response["X-Robots-Tag"] == "noindex, follow"
    assert "/leaderboard/" not in Client().get("/en/sitemap.xml").content.decode()
