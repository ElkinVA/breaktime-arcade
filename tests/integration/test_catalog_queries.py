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
    with django_assert_num_queries(2):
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


@pytest.mark.django_db
def test_catalog_fragment_skips_page_metadata_and_filter_lists(client, monkeypatch):
    from apps.catalog import views

    genre = _genre("puzzle", "Puzzle", "puzzle")
    game = _game(technical_id="fragment", genre=genre)

    def unexpected(*args, **kwargs):
        pytest.fail("A card fragment should not build page metadata or filter lists")

    for name in ("catalog_seo", "tag_options", "genre_options", "_ready_languages"):
        monkeypatch.setattr(views, name, unexpected)
    response = client.get("/en/games/", HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert f"/en/games/{game.slug}/" in response.content.decode()
    assert b"<html" not in response.content


@pytest.mark.django_db
def test_catalog_page_loads_active_languages_once_per_render(rf):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from apps.catalog.views import game_list
    from apps.i18n.models import Language

    for ready in (False, True, False):
        Language.objects.filter(code="de").update(is_active=ready)
        request = rf.get("/en/games/")
        request.LANGUAGE_CODE = "en"
        with CaptureQueriesContext(connection) as queries:
            response = game_list(request).render()
        reads = [q for q in queries if 'FROM "i18n_language"' in q["sql"]]
        assert len(reads) == 1
        codes = [lang.code for lang in request._ba_active_languages]
        assert ("de" in codes) == ready
        assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("fragment", [True, False])
def test_catalog_varies_full_page_and_card_fragment(client, fragment):
    response = client.get("/en/games/?sort=old", HTTP_HX_REQUEST=str(fragment).lower())
    assert response.status_code == 200
    assert (b"<html" in response.content) != fragment
    assert (b'id="catalog-genre"' in response.content) != fragment
    vary = {header.strip().lower() for header in response.headers["Vary"].split(",")}
    assert "hx-request" in vary


@pytest.mark.django_db
def test_partial_localization_keeps_selectable_terms(client, django_assert_num_queries):
    _genre("puzzle", "Puzzle", "puzzle")
    _tag("retro", "Retro")
    genre = _genre("arcade", "Arcade", "arcade")
    tag = _tag("friends", "Friends")
    genre.translations.filter(language__code="de").delete()
    tag.translations.filter(language__code="de").delete()
    _tag("skill", "Skill").translations.filter(language__code="de").update(name="   ")
    _tag("internal", "Hidden").translations.all().delete()
    game = _game(technical_id="party_game", genre=genre)
    game.tags.add(tag)
    with django_assert_num_queries(2):
        tags = tag_options("de")
        genres = genre_options("de")
    assert [item["name"] for item in tags] == ["Friends-en", "Retro-de", "Skill-en"]
    assert [item["name"] for item in genres] == ["Arcade-en", "Puzzle-de"]
    response = client.get("/de/games/?genre=arcade&tag=friends")
    assert response.status_code == 200
    html = response.content.decode()
    assert 'value="arcade" selected>Arcade-en' in html
    assert 'value="friends"' in html and "Friends-en" in html
    assert 'data-technical-id="party_game"' in html
    assert "Hidden-" not in html


@pytest.mark.django_db
def test_english_fallback_does_not_link_to_a_different_genre(client):
    local = _genre("puzzle", "Puzzle", "puzzle")
    fallback = _genre("arcade", "Arcade", "arcade")
    fallback.translations.filter(language__code="de").delete()
    local.translations.filter(language__code="de").update(slug="arcade-en")
    html = client.get("/de/").content.decode()
    assert 'href="/de/games/?genre=arcade"' in html
    assert html.count('href="/de/genres/arcade-en/"') == 1

    primary = _game(technical_id="fallback_primary", genre=fallback)
    additional = _game(technical_id="fallback_extra", genre=local)
    additional.additional_genres.add(fallback)
    for game in (primary, additional):
        page = client.get(f"/de/games/{game.slug}/")
        assert page.status_code == 200
        assert 'href="/de/games/?genre=arcade">Arcade-en</a>' in page.content.decode()
    filtered = client.get("/de/games/?genre=arcade").content.decode()
    for game in (primary, additional):
        assert f'data-technical-id="{game.technical_id}"' in filtered


def _add_version(game):
    from apps.catalog.models import GameVersion

    game.current_version = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="a" * 64,
        runtime_hash="b" * 64,
        sdk_version="1.1.0",
        size_bytes=1000,
        manifest={"demo": True},
        supported_languages=["en"],
    )
    game.save(update_fields=["current_version"])


@pytest.mark.django_db
def test_card_queries_skip_version_reports_and_editorial_fields(django_assert_num_queries):
    from apps.catalog.services.catalog import CatalogFilters, filter_games, localized_translation

    genre = _genre("puzzle", "Puzzle", "puzzle")
    first = _game(technical_id="first", genre=genre)
    second = _game(technical_id="second", genre=genre)
    first.translations.filter(language__code="de").delete()
    second.translations.filter(language__code="en").delete()
    _add_version(first)

    with django_assert_num_queries(3):
        a, b = filter_games(CatalogFilters()).order_by("technical_id")
        assert a.current_version.supported_languages == ["en"]
        assert b.current_version is None
        assert localized_translation(a, "de").name == "first en"
        assert localized_translation(b, "fr").description == "Description de"
        for game in [a, b]:
            assert {t.language.code for t in game.primary_genre.translations.all()} == {"en", "de"}
            assert all(t.slug and t.short_description for t in game.translations.all())

    assert {
        "manifest",
        "validation_report",
        "injection_report",
        "e2e_report",
    } <= a.current_version.get_deferred_fields()
    assert {"instructions", "controls", "search_vector"} <= localized_translation(
        a, "de"
    ).get_deferred_fields()
    assert "description" in list(a.primary_genre.translations.all())[0].get_deferred_fields()
    with django_assert_num_queries(3):
        detail = published_games().get(pk=a.pk)
        assert detail.current_version.manifest == {"demo": True}
        assert localized_translation(detail, "en").instructions == ""


@pytest.mark.django_db
def test_render_cards_without_reloading_deferred_fields(client, monkeypatch):
    from apps.catalog.models import Game, GameTranslation, GameVersion, Genre, GenreTranslation
    from apps.i18n.models import Language

    genre = _genre("arcade", "Arcade", "arcade")
    first = _game(technical_id="first", genre=genre)
    second = _game(technical_id="second", genre=genre)
    second.translations.filter(language__code="de").delete()
    second.translations.update(short_description="")
    _add_version(first)

    def unexpected_reload(instance, *args, **kwargs):
        pytest.fail(f"{type(instance).__name__} reloaded {kwargs.get('fields')} during render")

    for model in (Game, GameTranslation, GameVersion, Genre, GenreTranslation, Language):
        monkeypatch.setattr(model, "refresh_from_db", unexpected_reload)

    for path in ("/de/", "/de/games/", "/de/genres/arcade-de/"):
        response = client.get(path)
        assert response.status_code == 200
        assert b"first de" in response.content
        assert b"Description en" in response.content
        assert response.content.count(b'data-testid="card-play"') == 1
