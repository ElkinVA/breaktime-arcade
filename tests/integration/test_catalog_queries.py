"""Language lookup costs must be independent of the number of cards and SEO keys."""

import pytest
from django.test import override_settings
from test_catalog_game_taxonomy import _game, _genre, _tag

from apps.catalog.services.catalog import genre_options, published_games, tag_options
from apps.catalog.services.seo import catalog_seo, home_seo


@pytest.mark.django_db
def test_card_translations_and_genres_are_loaded_in_three_queries(django_assert_num_queries):
    genre = _genre("puzzle", "Puzzle", "puzzle")
    for i in range(4):
        _game(technical_id=f"drill_{i}", genre=genre)
    with django_assert_num_queries(3):
        games = list(published_games())
        assert len(games) == 4
        for game in games:
            for obj in (game, game.primary_genre):
                assert {t.language.code for t in obj.translations.all()} >= {"de", "en"}


@pytest.mark.django_db
@pytest.mark.parametrize("code", ["en", "de", "missing"])
def test_filter_lists_reuse_the_rows_that_determine_fallback(code, django_assert_num_queries):
    _genre("puzzle", "Puzzle", "puzzle")
    _tag("retro", "Retro")
    expected = "en" if code == "missing" else code
    with django_assert_num_queries(4 if code == "missing" else 2):
        assert genre_options(code)[0]["name"] == f"Puzzle-{expected}"
        assert tag_options(code)[0]["name"] == f"Retro-{expected}"


@pytest.mark.django_db
@pytest.mark.parametrize("seo", [home_seo, catalog_seo])
@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
def test_seo_uses_one_language_query_across_keys(seo, django_assert_num_queries):
    def render(code):
        return seo(code, ["de", "en"], canonical_url=f"https://portal.test/{code}/")

    english = render("en")
    with django_assert_num_queries(1):
        fallback = render("missing")
    assert (fallback.title, fallback.description) == (english.title, english.description)
