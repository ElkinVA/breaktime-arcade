"""Catalog filter language/combination, URL and HTMX behavior (§2.8)."""

from __future__ import annotations

import hashlib
from datetime import timedelta

import pytest
from django.core.cache import caches
from django.http import QueryDict
from django.test import Client, override_settings
from django.utils import timezone

from apps.catalog.models import (
    Game,
    GameTranslation,
    GameVersion,
    Genre,
    GenreTranslation,
    Tag,
    TagTranslation,
)
from apps.catalog.services.catalog import MAX_TAG_FILTERS, parse_filters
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


def _genre(code: str, *, name: str | None = None) -> Genre:
    genre = Genre.objects.create(code=code, sort_order=10)
    if name is not None:
        for language_code in ("en", "ru"):
            GenreTranslation.objects.create(
                genre=genre,
                language=Language.objects.get(code=language_code),
                name=name if language_code == "en" else f"{name} RU",
                slug=f"{code}-{language_code}",
            )
    return genre


def _tag(code: str) -> Tag:
    tag = Tag.objects.create(code=code)
    for language_code in ("en", "ru"):
        TagTranslation.objects.create(
            tag=tag,
            language=Language.objects.get(code=language_code),
            name=code,
            slug=f"{code}-{language_code}",
        )
    return tag


def _game(
    technical_id: str,
    genre: Genre,
    *,
    languages: tuple[str, ...] = ("en",),
    mobile: bool = True,
    minutes: int = 5,
    with_version: bool = True,
    published_at=None,
) -> Game:
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=f"slug-{technical_id.replace('_', '-')}",
        primary_genre=genre,
        status=Game.STATUS_PUBLISHED,
        published_at=published_at or timezone.now(),
        mobile_support=mobile,
        estimated_play_minutes=minutes,
    )
    for language_code in ("en", "ru"):
        GameTranslation.objects.create(
            game=game,
            language=Language.objects.get(code=language_code),
            name=f"{technical_id} {language_code}",
            slug=f"{game.slug}-{language_code}",
            short_description=f"Short {language_code}",
            description=f"Description {language_code}",
        )
    if with_version:
        digest = hashlib.sha256(technical_id.encode()).hexdigest()
        version = GameVersion.objects.create(
            game=game,
            semver="1.0.0",
            package_hash=digest,
            runtime_hash=digest,
            sdk_version="1.1.0",
            size_bytes=1,
            manifest={"id": technical_id},
            supported_languages=list(languages),
        )
        game.current_version = version
        game.save(update_fields=["current_version"])
    return game


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_language_filter_uses_current_version_supported_languages() -> None:
    genre = _genre("filter_language")
    both = _game("filter_both", genre, languages=("en", "ru"))
    english = _game("filter_english", genre, languages=("en",))
    russian = _game("filter_russian", genre, languages=("ru",))
    no_version = _game("filter_no_version", genre, with_version=False)

    russian_body = Client().get("/en/games/?language=ru").content.decode()
    assert f"/en/games/{both.slug}/" in russian_body
    assert f"/en/games/{russian.slug}/" in russian_body
    assert f"/en/games/{english.slug}/" not in russian_body
    assert f"/en/games/{no_version.slug}/" not in russian_body

    english_body = Client().get("/en/games/?language=en").content.decode()
    assert f"/en/games/{both.slug}/" in english_body
    assert f"/en/games/{english.slug}/" in english_body
    assert f"/en/games/{russian.slug}/" not in english_body
    assert f"/en/games/{no_version.slug}/" not in english_body


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_language_filter_combines_with_genre_tag_mobile_and_duration() -> None:
    puzzle = _genre("filter_puzzle")
    arcade = _genre("filter_arcade")
    retro = _tag("filter_retro")
    matching = _game(
        "filter_matching",
        puzzle,
        languages=("en", "ru"),
        mobile=True,
        minutes=20,
    )
    wrong_language = _game(
        "filter_wrong_language",
        puzzle,
        languages=("en",),
        mobile=True,
        minutes=20,
    )
    wrong_context = _game(
        "filter_wrong_context",
        arcade,
        languages=("en", "ru"),
        mobile=False,
        minutes=5,
    )
    matching.tags.add(retro)
    wrong_language.tags.add(retro)
    wrong_context.tags.add(retro)

    response = Client().get(
        "/en/games/",
        {
            "language": "ru",
            "genre": puzzle.code,
            "tag": retro.code,
            "mobile": "1",
            "duration": "long",
        },
    )

    assert response.status_code == 200
    body = response.content.decode()
    assert f"/en/games/{matching.slug}/" in body
    assert f"/en/games/{wrong_language.slug}/" not in body
    assert f"/en/games/{wrong_context.slug}/" not in body


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_language_filter_is_preserved_in_pagination_and_htmx_partial() -> None:
    genre = _genre("filter_pages")
    now = timezone.now()
    games = [
        _game(
            f"filter_page_{index:02d}",
            genre,
            languages=("en", "ru"),
            published_at=now - timedelta(minutes=index),
        )
        for index in range(50)
    ]

    response = Client().get("/en/games/?language=ru&sort=old&page=2")
    assert response.status_code == 200
    body = response.content.decode()
    assert 'data-testid="pagination"' in body
    assert "language=ru" in body
    assert "sort=old" in body
    assert "page=3" in body
    assert f"/en/games/{games[24].slug}/" in body

    partial = Client().get(
        "/en/games/?language=ru&sort=old&page=2",
        HTTP_HX_REQUEST="true",
    )
    assert partial.status_code == 200
    partial_body = partial.content.decode()
    assert "<html" not in partial_body
    assert f"/en/games/{games[24].slug}/" in partial_body
    assert "language=ru" in partial_body


def test_repeated_tag_filters_are_bounded() -> None:
    params = QueryDict(mutable=True)
    params.setlist("tag", [f"tag-{index}" for index in range(MAX_TAG_FILTERS + 8)])

    assert len(parse_filters(params).tags) == MAX_TAG_FILTERS


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_unknown_or_inactive_language_is_ignored() -> None:
    genre = _genre("filter_invalid")
    game = _game("filter_invalid_game", genre, languages=("en",))

    unknown = Client().get("/en/games/?language=zz")
    assert unknown.status_code == 200
    assert f"/en/games/{game.slug}/" in unknown.content.decode()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_language_filter_form_lists_active_languages_and_selection() -> None:
    _genre("filter_form")
    body = Client().get("/ru/games/?language=ru").content.decode()

    assert 'id="catalog-language"' in body
    assert 'name="language"' in body
    assert '<option value="ru" selected>Русский</option>' in body
    assert '<option value="en"' in body
    assert '<option value="de"' in body
