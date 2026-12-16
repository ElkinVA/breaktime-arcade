from __future__ import annotations

import json

import pytest
from django.templatetags.static import static
from django.test import Client, override_settings
from django.utils import timezone

from apps.catalog.models import (
    Game,
    GameAsset,
    GameTranslation,
    Genre,
    GenreTranslation,
    Tag,
    TagTranslation,
)
from apps.i18n.models import Language


def _genre(code: str, name: str, slug: str) -> Genre:
    genre = Genre.objects.create(code=code)
    for language in Language.objects.filter(code__in=["en", "de"]):
        GenreTranslation.objects.create(
            genre=genre,
            language=language,
            name=f"{name}-{language.code}",
            slug=f"{slug}-{language.code}",
        )
    return genre


def _tag(code: str, name: str) -> Tag:
    tag = Tag.objects.create(code=code)
    for language in Language.objects.filter(code__in=["en", "de"]):
        TagTranslation.objects.create(
            tag=tag,
            language=language,
            name=f"{name}-{language.code}",
            slug=f"{code}-{language.code}",
        )
    return tag


def _game(
    *,
    technical_id: str,
    slug: str,
    genre: Genre,
    status: str = Game.STATUS_PUBLISHED,
    mobile: bool = True,
    minutes: int = 5,
    name: str = "Game",
    translation_slug: str | None = None,
) -> Game:
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=slug,
        primary_genre=genre,
        status=status,
        published_at=timezone.now() if status == Game.STATUS_PUBLISHED else None,
        mobile_support=mobile,
        estimated_play_minutes=minutes,
    )
    for language in Language.objects.filter(code__in=["en", "de"]):
        GameTranslation.objects.create(
            game=game,
            language=language,
            name=f"{name} {language.code}",
            slug=(translation_slug or slug) + f"-{language.code}",
            short_description=f"Short {language.code}",
            description=f"Description {language.code}",
        )
    return game


@pytest.mark.django_db
def test_catalog_lists_only_published_games_and_filters() -> None:
    puzzle = _genre("puzzle", "Puzzle", "puzzle")
    arcade = _genre("arcade", "Arcade", "arcade")
    _game(
        technical_id="pub_game",
        slug="pub-game",
        genre=puzzle,
        mobile=True,
        minutes=5,
    )
    _game(
        technical_id="draft_game",
        slug="draft-game",
        genre=arcade,
        status=Game.STATUS_DRAFT,
    )
    client = Client()

    all_games = client.get("/en/games/")
    assert all_games.status_code == 200
    assert "/en/games/pub-game/" in all_games.content.decode()
    assert "/en/games/draft-game/" not in all_games.content.decode()

    filtered = client.get("/en/games/?genre=puzzle&mobile=1&duration=short")
    assert filtered.status_code == 200
    assert "/en/games/pub-game/" in filtered.content.decode()

    wrong_duration = client.get("/en/games/?duration=epic")
    assert "/en/games/pub-game/" not in wrong_duration.content.decode()


@pytest.mark.django_db
def test_catalog_filters_by_additional_genre_and_tags() -> None:
    primary = _genre("puzzle", "Puzzle", "puzzle")
    additional = _genre("strategy", "Strategy", "strategy")
    tag = _tag("retro", "Retro")
    game = _game(technical_id="tagged_game", slug="tagged-game", genre=primary)
    game.additional_genres.add(additional)
    game.tags.add(tag)
    client = Client()

    by_additional = client.get("/en/games/?genre=strategy")
    by_tag = client.get("/en/games/?tag=retro")

    assert "/en/games/tagged-game/" in by_additional.content.decode()
    assert "/en/games/tagged-game/" in by_tag.content.decode()
    assert "Retro-en" in by_tag.content.decode()
    genre_page = client.get("/en/genres/strategy-en/")
    assert "/en/games/tagged-game/" in genre_page.content.decode()


@pytest.mark.django_db
def test_catalog_search_requires_two_characters_and_matches_translation() -> None:
    genre = _genre("logic", "Logic", "logic")
    _game(
        technical_id="search_game",
        slug="search-game",
        genre=genre,
        name="UniqueWord",
    )
    client = Client()

    one_char = client.get("/en/games/?q=U")
    assert one_char.status_code == 200
    assert "UniqueWord en" not in one_char.content.decode()

    match = client.get("/en/games/?q=Unique")
    assert match.status_code == 200
    assert "UniqueWord en" in match.content.decode()


@pytest.mark.django_db
def test_catalog_fts_matches_terms_across_name_and_description() -> None:
    genre = _genre("platformer", "Platformer", "platformer")
    _game(
        technical_id="fts_game",
        slug="fts-game",
        genre=genre,
        name="Alpha Beta",
    )
    GameTranslation.objects.filter(game__technical_id="fts_game", language__code="en").update(
        description="Gamma Delta"
    )
    client = Client()

    response = client.get("/en/games/?q=Alpha+Gamma")

    assert response.status_code == 200
    assert "/en/games/fts-game/" in response.content.decode()
    assert (
        GameTranslation.objects.get(
            game__technical_id="fts_game", language__code="en"
        ).search_vector
        is not None
    )


@pytest.mark.django_db
def test_catalog_search_returns_each_game_once_across_translations() -> None:
    genre = _genre("dupes", "Dupes", "dupes")
    _game(
        technical_id="duplicate_search_game",
        slug="duplicate-search-game",
        genre=genre,
        name="DuplicateWord",
    )
    client = Client()

    response = client.get("/en/games/?q=DuplicateWord")

    assert response.status_code == 200
    assert response.content.decode().count('data-testid="game-card"') == 1


@pytest.mark.django_db
def test_catalog_search_uses_language_fts_config_through_subquery() -> None:
    genre = _genre("russian", "Russian", "russian")
    game = _game(
        technical_id="russian_fts_game",
        slug="russian-fts-game",
        genre=genre,
        name="Alpha",
    )
    ru = Language.objects.get(code="ru")
    translation = GameTranslation.objects.create(
        game=game,
        language=ru,
        name="Alpha RU",
        slug="russian-fts-game-ru",
        short_description="Short",
        description="играть",
    )
    GameTranslation.objects.filter(pk=translation.pk).update(search_vector=None)

    response = Client().get("/ru/games/?q=играл")

    assert response.status_code == 200
    assert response.content.decode().count('data-testid="game-card"') == 1


@pytest.mark.django_db
def test_catalog_search_unaccents_diacritics_and_refresh_task() -> None:
    genre = _genre("simulator", "Simulator", "simulator")
    _game(
        technical_id="accent_game",
        slug="accent-game",
        genre=genre,
        name="Café",
    )
    translation = GameTranslation.objects.get(game__technical_id="accent_game", language__code="en")
    GameTranslation.objects.filter(pk=translation.pk).update(search_vector=None)

    from apps.catalog.tasks import refresh_catalog_search_vectors

    assert refresh_catalog_search_vectors() >= 1
    translation.refresh_from_db()
    assert translation.search_vector is not None

    response = Client().get("/en/games/?q=Cafe")
    assert response.status_code == 200
    assert "/en/games/accent-game/" in response.content.decode()


@pytest.mark.django_db
def test_catalog_detail_accepts_game_and_translation_slug_and_hides_draft() -> None:
    genre = _genre("casual", "Casual", "casual")
    _game(
        technical_id="detail_game",
        slug="detail-game",
        genre=genre,
        translation_slug="localized-detail",
    )
    client = Client()

    by_game = client.get("/en/games/detail-game/")
    by_translation = client.get("/en/games/localized-detail-en/")
    assert by_game.status_code == 200
    assert by_translation.status_code == 200
    assert "Game en" in by_game.content.decode()

    draft = _game(
        technical_id="draft_detail",
        slug="draft-detail",
        genre=genre,
        status=Game.STATUS_DRAFT,
    )
    assert client.get(f"/en/games/{draft.slug}/").status_code == 404
    assert client.get("/en/games/unknown-game/").status_code == 404


@pytest.mark.django_db
def test_catalog_falls_back_to_english_and_escapes_user_content() -> None:
    genre = _genre("strategy", "Strategy", "strategy")
    _game(
        technical_id="fallback_game",
        slug="fallback-game",
        genre=genre,
        name="<script>alert(1)</script>",
    )
    client = Client()

    german = client.get("/de/games/fallback-game/")

    assert german.status_code == 200
    content = german.content.decode()
    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content


@pytest.mark.django_db
def test_genre_page_and_htmx_partial() -> None:
    genre = _genre("racing", "Racing", "racing")
    _game(technical_id="race_game", slug="race-game", genre=genre)
    client = Client()

    genre_page = client.get("/en/genres/racing-en/")
    assert genre_page.status_code == 200
    assert "/en/games/race-game/" in genre_page.content.decode()

    partial = client.get("/en/games/?genre=racing", HTTP_HX_REQUEST="true")
    assert partial.status_code == 200
    assert "<html" not in partial.content.decode()
    assert "/en/games/race-game/" in partial.content.decode()


@pytest.mark.django_db
def test_game_leaderboard_page_renders() -> None:
    genre = _genre("leaderboard_page", "Leaderboard", "leaderboard-page")
    _game(technical_id="leaderboard_page", slug="leaderboard-page", genre=genre)

    response = Client().get("/en/games/leaderboard-page/leaderboard/")

    assert response.status_code == 200
    assert "No records yet." in response.content.decode()


@pytest.mark.django_db
def test_game_leaderboard_disabled_is_not_available() -> None:
    genre = _genre("leaderboard_disabled", "Disabled", "leaderboard-disabled")
    game = _game(
        technical_id="leaderboard_disabled",
        slug="leaderboard-disabled",
        genre=genre,
    )
    Game.objects.filter(pk=game.pk).update(leaderboard_enabled=False)

    response = Client().get("/en/games/leaderboard-disabled/leaderboard/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_game_detail_renders_cover_and_localized_screenshot_alts() -> None:
    genre = _genre("visual", "Visual", "visual")
    game = _game(technical_id="visual_game", slug="visual-game", genre=genre)
    GameAsset.objects.create(
        game=game,
        type=GameAsset.TYPE_COVER,
        file="games/assets/visual-cover.webp",
        alt={"en": "Neon cover", "de": "Neon-Cover"},
    )
    GameAsset.objects.create(
        game=game,
        type=GameAsset.TYPE_SCREENSHOT,
        file="games/assets/visual-screen.webp",
        alt={"en": "Neon screenshot", "de": "Neon-Screenshot"},
        sort_order=1,
    )

    response = Client().get("/en/games/visual-game/")
    content = response.content.decode()

    assert response.status_code == 200
    assert "visual-cover.webp" in content
    assert "Neon cover" in content
    assert "visual-screen.webp" in content
    assert "Neon screenshot" in content
    assert "data-gallery-link" in content
    assert static("src/js/gallery.js") in content
    assert "data-step=" not in content
    for code, label in {
        "en": "Screenshots",
        "de": "Screenshots",
        "nl": "Schermafbeeldingen",
        "ru": "Снимки игры",
        "fr": "Captures d’écran",
        "es": "Capturas de pantalla",
    }.items():
        body = Client().get(f"/{code}/games/visual-game/").content.decode()
        assert f'aria-label="{label}"' in body
        assert "catalog.zoom_image" not in body
    game.assets.filter(type=GameAsset.TYPE_SCREENSHOT).delete()
    body = Client().get("/en/games/visual-game/").content.decode()
    assert "data-gallery-link" not in body
    assert static("src/js/gallery.js") not in body


@pytest.mark.django_db
def test_detail_shows_keyboard_and_touch_controls_with_or_without_instructions() -> None:
    game = _game(technical_id="keys", slug="keys", genre=_genre("skill", "Skill", "skill"))
    game.translations.filter(language__code="en").update(
        instructions="Collect the stars.", controls="Move with <Left> & <Right>.\nSwipe to turn."
    )
    game.translations.filter(language__code="de").update(controls="Zum Lenken wischen.")
    client = Client()
    for code in ("en", "fr"):
        body = client.get(f"/{code}/games/keys/").content.decode()
        assert "Collect the stars." in body
        assert "Move with &lt;Left&gt; &amp; &lt;Right&gt;." in body
        assert "Swipe to turn." in body
        assert "Zum Lenken wischen." not in body
    german = client.get("/de/games/keys/").content.decode()
    assert "Zum Lenken wischen." in german
    assert "Swipe to turn." not in german


@pytest.mark.django_db
@pytest.mark.parametrize("controls", ["", "  ", "  Tap the screen.  "])
def test_detail_omits_blank_or_duplicate_controls(controls: str) -> None:
    game = _game(technical_id="tap", slug="tap", genre=_genre("puzzle", "Puzzle", "puzzle"))
    game.translations.update(instructions="Tap the screen.", controls=controls)
    body = Client().get("/en/games/tap/").content.decode()
    assert body.count("Tap the screen.") == 1
    assert 'data-testid="game-controls"' not in body


@pytest.mark.django_db
def test_card_scripts_and_styles_follow_manifest_changes_and_rollback(tmp_path):
    genre = _genre("assets", "Assets", "assets")
    game = _game(technical_id="asset_game", slug="asset-game", genre=genre)
    GameAsset.objects.create(
        game=game,
        type=GameAsset.TYPE_SCREENSHOT,
        file="games/assets/screen.webp",
        alt={"en": "Example"},
        sort_order=1,
    )
    assets = (
        "src/js/rating.js",
        "src/js/gallery.js",
        "dist/app.css",
        "dist/vendor/htmx.min.js",
        "src/js/main.js",
    )
    for version in ("a", "b"):
        root = tmp_path / version
        root.mkdir()
        paths = {}
        for asset in assets:
            stem, ext = asset.rsplit(".", 1)
            paths[asset] = f"{stem}.{version * 12}.{ext}"
        (root / "staticfiles.json").write_text(json.dumps({"version": "1.1", "paths": paths}))

    for version in ("a", "b", "a", None):
        root = tmp_path / version if version else tmp_path
        with override_settings(DEBUG=False, STATIC_ROOT=root, STATIC_URL="/assets/"):
            response = Client().get("/en/games/asset-game/")
            assert response.status_code == 200
            html = response.content.decode()
            for asset in assets:
                stem, ext = asset.rsplit(".", 1)
                expected = f"{stem}.{version * 12}.{ext}" if version else asset
                attr = "href" if ext == "css" else "src"
                assert html.count(f'{attr}="/assets/{expected}"') == 1
