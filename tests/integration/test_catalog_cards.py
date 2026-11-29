"""Public game card: cover, description clamp, Play CTA, duration buckets (§2.8)."""

from __future__ import annotations

import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import caches
from django.core.files.storage import default_storage
from django.test import Client, override_settings
from django.utils import timezone

from apps.catalog.models import (
    Game,
    GameAsset,
    GameTranslation,
    GameVersion,
    Genre,
    GenreTranslation,
)
from apps.i18n.models import Language

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    caches["default"].clear()
    caches["throttle"].clear()
    yield
    caches["default"].clear()
    caches["throttle"].clear()


def _genre(code: str, name: str, slug: str) -> Genre:
    genre = Genre.objects.create(code=code)
    for language in Language.objects.filter(code__in=["en", "ru"]):
        GenreTranslation.objects.create(
            genre=genre,
            language=language,
            name=f"{name}-{language.code}",
            slug=f"{slug}-{language.code}",
        )
    return genre


def _game(
    technical_id: str,
    genre: Genre,
    *,
    minutes: int = 10,
    version: bool = True,
    short_en: str = "Short English description.",
    short_ru: str = "Короткое русское описание.",
    name_en: str = "Card game",
    name_ru: str = "Игра карточки",
    published_delta: timedelta = timedelta(minutes=1),
) -> Game:
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=f"slug-{technical_id}",
        primary_genre=genre,
        status=Game.STATUS_PUBLISHED,
        published_at=timezone.now() - published_delta,
        estimated_play_minutes=minutes,
    )
    for language, name, short in (
        ("en", name_en, short_en),
        ("ru", name_ru, short_ru),
    ):
        GameTranslation.objects.create(
            game=game,
            language=Language.objects.get(code=language),
            name=name,
            slug=f"{game.slug}-{language}",
            short_description=short,
            description=f"Full description for {technical_id} in {language}.",
        )
    if version:
        game_version = GameVersion.objects.create(
            game=game,
            semver="1.0.0",
            package_hash="a" * 64,
            runtime_hash="b" * 64,
            sdk_version="1.2.0",
            size_bytes=1,
            manifest={},
            supported_languages=["en", "ru"],
        )
        game.current_version = game_version
        game.save(update_fields=["current_version"])
    return game


def _cover(game: Game, *, alt_en: str = "Cover alt", alt_ru: str = "Альт обложки") -> GameAsset:
    return GameAsset.objects.create(
        game=game,
        type=GameAsset.TYPE_COVER,
        file=f"games/assets/{game.technical_id}-cover.png",
        alt={"en": alt_en, "ru": alt_ru},
        width=1280,
        height=720,
    )


def _article(content: str, technical_id: str) -> str:
    match = re.search(
        rf'data-technical-id="{re.escape(technical_id)}".*?</article>',
        content,
        re.S,
    )
    assert match is not None, f"card {technical_id} not rendered"
    return match.group(0)


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_card_renders_16_9_cover_metadata_and_play_cta() -> None:
    genre = _genre("card_genre", "Card", "card-genre")
    game = _game("card_full", genre)
    cover = _cover(game)
    with patch.object(default_storage, "exists", return_value=True):
        content = Client().get("/en/games/").content.decode()
    card = _article(content, game.technical_id)
    assert 'data-testid="card-cover"' in card
    assert "aspect-video" in card
    assert cover.file.url in card
    assert 'alt="Cover alt"' in card
    assert 'width="1280"' in card
    assert 'height="720"' in card
    assert 'loading="lazy"' in card
    assert 'data-testid="card-play"' in card
    assert f'href="/en/games/{game.slug}/play/"' in card
    assert f'href="/en/games/{game.slug}/"' in card
    assert 'data-testid="card-description"' in card
    assert "credits" not in card
    assert "Popularity (30 days)" in card


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_card_without_cover_uses_placeholder_and_never_technical_filename() -> None:
    genre = _genre("card_nocover_genre", "NoCover", "card-nocover-genre")
    game = _game("card_nocover", genre)

    content = Client().get("/en/games/").content.decode()
    card = _article(content, game.technical_id)

    assert 'data-testid="card-cover-placeholder"' in card
    assert 'data-testid="card-cover"' not in card
    assert "games/assets" not in card
    assert "Cover not available" in card


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_card_hides_play_without_published_version_but_keeps_detail_link() -> None:
    genre = _genre("card_noversion_genre", "NoVersion", "card-noversion-genre")
    game = _game("card_noversion", genre, version=False)

    content = Client().get("/en/games/").content.decode()
    card = _article(content, game.technical_id)

    assert 'data-testid="card-play"' not in card
    assert f'href="/en/games/{game.slug}/"' in card

    detail = Client().get(f"/en/games/{game.slug}/")
    assert detail.status_code == 200
    assert "Play — unavailable" in detail.content.decode()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_card_clamps_description_to_120_chars_while_detail_keeps_full_text() -> None:
    genre = _genre("card_long_genre", "Long", "card-long-genre")
    long_en = "A" * 150
    long_ru = "Б" * 150
    game = _game(
        "card_long",
        genre,
        short_en=long_en,
        short_ru=long_ru,
    )

    english = Client().get("/en/games/").content.decode()
    card = _article(english, game.technical_id)
    assert ("A" * 119) + "…" in card
    assert long_en not in card
    assert "[overflow-wrap:anywhere]" in card
    assert "line-clamp-2" in card

    russian = Client().get("/ru/games/").content.decode()
    ru_card = _article(russian, game.technical_id)
    assert ("Б" * 119) + "…" in ru_card
    assert long_ru not in ru_card

    detail = Client().get(f"/en/games/{game.slug}/")
    assert detail.status_code == 200
    assert long_en in detail.content.decode()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_card_ignores_non_string_alt_values() -> None:
    genre = _genre("card_bad_alt_genre", "BadAlt", "card-bad-alt-genre")
    game = _game("card_bad_alt", genre, name_en="Readable fallback")
    GameAsset.objects.create(
        game=game,
        type=GameAsset.TYPE_COVER,
        file=f"games/assets/{game.technical_id}-cover.png",
        alt={"en": ["not", "a", "string"], "ru": {"nested": "value"}},
    )

    with patch.object(default_storage, "exists", return_value=True):
        content = Client().get("/en/games/").content.decode()

    card = _article(content, game.technical_id)
    assert 'alt="Readable fallback"' in card
    assert "not a string" not in card


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_card_description_keeps_exactly_120_and_truncates_121() -> None:
    genre = _genre("card_clamp_genre", "Clamp", "card-clamp-genre")
    exact = _game("card_exact_120", genre, short_en="B" * 120)
    over = _game("card_over_120", genre, short_en="C" * 121)

    content = Client().get("/en/games/").content.decode()
    exact_card = _article(content, exact.technical_id)
    assert ("B" * 120) in exact_card
    assert (("B" * 120) + "…") not in exact_card

    over_card = _article(content, over.technical_id)
    assert (("C" * 119) + "…") in over_card
    assert ("C" * 121) not in over_card


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_duration_buckets_have_no_overlap_or_gap_at_integer_boundaries() -> None:
    genre = _genre("card_duration_genre", "Duration", "card-duration-genre")
    cases = {
        5: ("short", "≤5 min"),
        6: ("medium", ">5–15 min"),
        15: ("medium", ">5–15 min"),
        16: ("long", ">15–30 min"),
        30: ("long", ">15–30 min"),
        31: ("epic", ">30 min"),
    }
    games = {minutes: _game(f"card_minutes_{minutes}", genre, minutes=minutes) for minutes in cases}

    for minutes, (bucket, label) in cases.items():
        card = _article(Client().get("/en/games/").content.decode(), games[minutes].technical_id)
        assert label.replace(">", "&gt;") in card, minutes
        response = Client().get("/en/games/", {"duration": bucket})
        body = response.content.decode()
        for other_minutes, other_game in games.items():
            expected = other_minutes in {m for m, (b, _label) in cases.items() if b == bucket}
            assert (f"/en/games/{other_game.slug}/" in body) is expected, (
                minutes,
                bucket,
                other_minutes,
            )


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_home_places_genres_after_hero_before_game_blocks() -> None:
    genre = _genre("card_home_genre", "Home", "card-home-genre")
    _game("card_home_game", genre)

    content = Client().get("/en/").content.decode()
    hero = content.index("Short games for a quick break")
    genres = content.index('data-testid="home-genres"')
    popular = content.index('data-testid="home-popular"')
    rated = content.index('data-testid="home-rated"')
    new = content.index('data-testid="home-new"')
    cta = content.index('data-testid="home-catalog-cta"')

    assert hero < genres < popular < rated < new < cta
    assert 'href="/en/genres/card-home-genre-en/"' in content
