"""Permanent 301 redirects for changed game and translation slugs (§2.4.1, §2.6)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.db import IntegrityError
from django.test import Client
from django.utils import timezone

from apps.catalog.models import Game, GameSlugHistory, GameTranslation, Genre
from apps.catalog.services.slugs import record_game_slug, record_translation_slug
from apps.i18n.models import Language


def _genre(code: str) -> Genre:
    return Genre.objects.create(code=code)


def _game(*, technical_id: str, slug: str) -> Game:
    return Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=slug,
        primary_genre=_genre(f"genre_{technical_id}"),
        status=Game.STATUS_PUBLISHED,
        published_at=timezone.now(),
    )


def _translation(game: Game, code: str, slug: str) -> GameTranslation:
    return GameTranslation.objects.create(
        game=game,
        language=Language.objects.get(code=code),
        name=f"Name {code}",
        slug=slug,
        short_description="Short",
        description="Description",
    )


@pytest.mark.django_db
def test_game_slug_change_records_old_slug_and_redirects() -> None:
    game = _game(technical_id="slug_game", slug="old-game-slug")

    game.slug = "new-game-slug"
    game.save()

    history = GameSlugHistory.objects.get(game=game)
    assert history.slug == "old-game-slug"
    assert history.language_id is None

    response = Client().get("/en/games/old-game-slug/")

    assert response.status_code == 301
    assert response["Location"] == "/en/games/new-game-slug/"
    assert Client().get("/en/games/new-game-slug/").status_code == 200


@pytest.mark.django_db
def test_translation_slug_change_records_old_slug_and_redirects_to_language() -> None:
    game = _game(technical_id="translated_slug_game", slug="translated-game")
    translation = _translation(game, "en", "old-localized-slug")
    _translation(game, "de", "de-current-slug")

    translation.slug = "new-localized-slug"
    # The importer persists translations with explicit update_fields.
    translation.save(update_fields=["slug", "updated_at"])

    history = GameSlugHistory.objects.get(game=game, language__code="en")
    assert history.slug == "old-localized-slug"

    response = Client().get("/en/games/old-localized-slug/")

    assert response.status_code == 301
    assert response["Location"] == "/en/games/new-localized-slug/"
    assert Client().get("/en/games/new-localized-slug/").status_code == 200


@pytest.mark.django_db
def test_multi_change_chain_redirects_to_current_slug() -> None:
    game = _game(technical_id="chained_slug_game", slug="chain-a")

    game.slug = "chain-b"
    game.save()
    game.slug = "chain-c"
    game.save()

    assert set(GameSlugHistory.objects.filter(game=game).values_list("slug", flat=True)) == {
        "chain-a",
        "chain-b",
    }

    client = Client()
    first = client.get("/en/games/chain-a/")
    second = client.get("/en/games/chain-b/")

    assert first.status_code == 301
    assert first["Location"] == "/en/games/chain-c/"
    assert second.status_code == 301
    assert second["Location"] == "/en/games/chain-c/"
    assert client.get("/en/games/chain-c/").status_code == 200


@pytest.mark.django_db
def test_unknown_slug_still_returns_404() -> None:
    _game(technical_id="known_slug_game", slug="known-game")

    response = Client().get("/en/games/never-existed/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_old_slug_of_unpublished_and_unknown_slugs_does_not_redirect() -> None:
    draft = _game(technical_id="draft_slug_game", slug="draft-old-slug")
    draft.status = Game.STATUS_DRAFT
    draft.published_at = None
    draft.save()
    draft.slug = "draft-new-slug"
    draft.save()
    assert GameSlugHistory.objects.filter(game=draft, slug="draft-old-slug").exists()

    assert Client().get("/en/games/draft-old-slug/").status_code == 404


@pytest.mark.django_db
def test_localized_old_slug_does_not_redirect_in_another_language() -> None:
    game = _game(technical_id="cross_language_slug_game", slug="cross-language-game")
    translation = _translation(game, "en", "old-english-slug")
    _translation(game, "de", "de-current-slug")

    translation.slug = "new-english-slug"
    translation.save(update_fields=["slug", "updated_at"])

    assert GameSlugHistory.objects.filter(
        game=game, language__code="en", slug="old-english-slug"
    ).exists()

    # A localized history row only belongs to its own language: the old English
    # slug must not send a German visitor to the English canonical URL.
    response = Client().get("/de/games/old-english-slug/")

    assert response.status_code == 404

    # The same old slug still redirects for the language that owns it.
    own_language = Client().get("/en/games/old-english-slug/")
    assert own_language.status_code == 301
    assert own_language["Location"] == "/en/games/new-english-slug/"


@pytest.mark.django_db
def test_record_slug_survives_concurrent_insert_integrity_error() -> None:
    game = _game(technical_id="concurrent_slug_game", slug="concurrent-game")
    translation = _translation(game, "en", "concurrent-english")

    # Both history rows already exist: the competing request committed first.
    GameSlugHistory.objects.create(game=game, language=None, slug="raced-neutral-slug")
    GameSlugHistory.objects.create(
        game=game,
        language=translation.language,
        slug="raced-localized-slug",
    )

    with patch.object(
        GameSlugHistory.objects,
        "get_or_create",
        side_effect=IntegrityError("duplicate key value violates unique constraint"),
    ):
        record_game_slug(game, "raced-neutral-slug")
        record_translation_slug(translation, "raced-localized-slug")

    assert (
        GameSlugHistory.objects.filter(
            game=game, language__isnull=True, slug="raced-neutral-slug"
        ).count()
        == 1
    )
    assert (
        GameSlugHistory.objects.filter(
            game=game, language__code="en", slug="raced-localized-slug"
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_same_slug_in_two_languages_opens_the_right_game_on_all_three_routes() -> None:
    from apps.catalog.models import GameVersion

    alpha = _game(technical_id="alpha", slug="alpha")
    beta = _game(technical_id="beta", slug="beta")
    _translation(alpha, "de", "shared")
    _translation(alpha, "en", "alpha-en")
    _translation(beta, "en", "shared")
    for game in (alpha, beta):
        game.current_version = GameVersion.objects.create(
            game=game,
            semver="1.0.0",
            package_hash="a" * 64,
            runtime_hash="b" * 64,
            sdk_version="1.1.0",
            size_bytes=1,
            manifest={},
            supported_languages=["en"],
        )
        game.save(update_fields=["current_version"])
    client = Client()
    for suffix in ("", "play/", "leaderboard/"):
        for code, game in [("en", beta), ("de", alpha), ("fr", beta)]:
            response = client.get(f"/{code}/games/shared/{suffix}")
            assert response.status_code == 200
            assert response.context_data["game"] == game
            links = response.context_data["language_paths"]
            for target in ("de", "en", "fr"):
                assert client.get(links[target]).context_data["game"] == game
                assert links[target].endswith(f"/{suffix}")


@pytest.mark.django_db
def test_portal_slug_outranks_another_games_translation_in_links_and_redirects() -> None:
    alias = _game(technical_id="alias", slug="alias")
    translation = _translation(alias, "en", "previous")
    owner = _game(technical_id="owner", slug="owner")
    translation.slug = owner.slug
    translation.save(update_fields=["slug"])
    client = Client()
    assert client.get("/en/games/owner/").context_data["game"] == owner
    assert client.get("/en/games/previous/")["Location"] == "/en/games/alias/"
    detail = client.get("/en/games/alias/")
    assert detail.context_data["seo"].canonical_url.endswith("/en/games/alias/")
    assert b"/en/games/alias/" in client.get("/en/sitemap.xml").content


@pytest.mark.django_db
def test_alias_lookup_is_batched_and_only_shadows_the_fallback(django_assert_num_queries) -> None:
    from apps.catalog.services.catalog import published_games
    from apps.catalog.services.slugs import public_game_slugs

    original = _game(technical_id="original", slug="original")
    _translation(original, "en", "cards")
    _translation(original, "de", "karten")
    fallback = _game(technical_id="fallback", slug="fallback")
    _translation(fallback, "en", "karten")
    games = list(published_games())
    with django_assert_num_queries(2):
        paths = public_game_slugs(games, ["en", "de", "fr"])
    assert paths[original.pk] == {"en": "cards", "de": "karten", "fr": "cards"}
    assert paths[fallback.pk] == {"en": "karten", "de": "fallback", "fr": "karten"}
    for game in games:
        for code, slug in paths[game.pk].items():
            response = Client().get(f"/{code}/games/{slug}/")
            assert response.context_data["game"] == game


@pytest.mark.django_db
def test_old_language_switch_bookmarks_require_an_unambiguous_game() -> None:
    first = _game(technical_id="first", slug="first")
    _translation(first, "de", "stern")
    _translation(first, "nl", "stern")
    client = Client()
    address = "/fr/games/stern/"
    page = client.get(address + "?page=2")
    assert page.context_data["game"] == first
    assert page.context_data["language_paths"]["nl"] == "/nl/games/first/?page=2"
    second = _game(technical_id="second", slug="second")
    _translation(second, "es", "stern")
    assert client.get(address).status_code == 404
    assert client.get("/es/games/stern/").context_data["game"] == second
