"""Публичный каталог: только published, фильтры и поиск (§2.8)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.contrib.postgres.search import (
    SearchQuery,
    SearchRank,
    SearchVector,
    TrigramSimilarity,
)
from django.core.exceptions import SuspiciousFileOperation
from django.db.models import (
    F,
    FloatField,
    IntegerField,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Value,
)
from django.db.models.functions import Coalesce

from apps.catalog.models import (
    Game,
    GameAsset,
    GameTranslation,
    Genre,
    GenreTranslation,
    Tag,
    TagTranslation,
)
from apps.catalog.services.localization import localization_coverage
from apps.catalog.services.popularity import popularity_counts, popularity_subquery
from apps.catalog.services.search import Unaccent
from apps.i18n.models import Language
from apps.i18n.services.language_registry import get_active_language_codes_safely
from apps.ratings.models import GameRatingAggregate
from apps.ratings.services.aggregates import summaries as rating_summaries

SEARCH_MIN_QUERY_LENGTH = 2
MAX_TAG_FILTERS = 32

DURATION_BUCKETS = {
    "short": (0, 5),
    "medium": (6, 15),
    "long": (16, 30),
    "epic": (31, 10_000),
}


def duration_bucket(minutes: int) -> str:
    """Map integer estimated minutes to the approved non-overlapping buckets.

    BA-PLAT §2.8 boundaries: ≤5, >5–15, >15–30, >30. The DB field is an
    integer, so the half-open labels map to the inclusive ranges below with no
    gaps or overlaps (5, 6, 15, 16, 30, 31 are the boundary cases).
    """
    if minutes <= 5:
        return "short"
    if minutes <= 15:
        return "medium"
    if minutes <= 30:
        return "long"
    return "epic"


SORT_NEW = "new"
SORT_OLD = "old"
SORT_POPULAR = "popular"
SORT_RATING = "rating"
SORT_VOTES = "votes"
SORT_CHOICES = {SORT_NEW, SORT_OLD, SORT_POPULAR, SORT_RATING, SORT_VOTES}

HOME_BLOCK_LIMIT = 6


@dataclass(frozen=True)
class CatalogFilters:
    q: str = ""
    genre: str = ""
    language: str = ""
    tags: tuple[str, ...] = ()
    mobile: bool = False
    duration: str = ""
    sort: str = SORT_NEW


def _tag_values(params: Any) -> tuple[str, ...]:
    if hasattr(params, "getlist"):
        values = params.getlist("tag")
    else:
        value = params.get("tag")
        values = [value] if value else []
    cleaned = [str(value).strip()[:64] for value in values if str(value).strip()]
    return tuple(cleaned[:MAX_TAG_FILTERS])


def _language_value(params: Any) -> str:
    raw = str(params.get("language") or "").strip().lower()[:8]
    if not raw:
        return ""
    # Only active site languages are visible in the filter. Treat stale or
    # attacker-supplied codes like the other unknown filter values.
    return raw if raw in set(get_active_language_codes_safely()) else ""


def parse_filters(params: Any) -> CatalogFilters:
    duration = str(params.get("duration") or "")
    if duration not in DURATION_BUCKETS:
        duration = ""
    sort = str(params.get("sort") or SORT_NEW)
    if sort not in SORT_CHOICES:
        sort = SORT_NEW
    return CatalogFilters(
        q=str(params.get("q") or "").strip()[:80],
        genre=str(params.get("genre") or "").strip()[:32],
        language=_language_value(params),
        tags=_tag_values(params),
        mobile=str(params.get("mobile") or "").lower() in {"1", "true", "on", "yes"},
        duration=duration,
        sort=sort,
    )


def _rating_sort_annotations() -> tuple[Coalesce, Coalesce]:
    aggregates = GameRatingAggregate.objects.filter(game=OuterRef("pk"))
    wr_score = Subquery(aggregates.values("wr_score")[:1], output_field=FloatField())
    vote_count = Subquery(aggregates.values("count")[:1], output_field=IntegerField())
    return (
        Coalesce(wr_score, Value(0.0), output_field=FloatField()),
        Coalesce(vote_count, Value(0), output_field=IntegerField()),
    )


def published_games(*, for_cards: bool = False) -> QuerySet[Game]:
    games = Game.objects.filter(status=Game.STATUS_PUBLISHED).select_related(
        "primary_genre", "current_version"
    )
    translations = GameTranslation.objects.select_related("language")
    genres = GenreTranslation.objects.select_related("language")
    if for_cards:
        # Keep all languages for alias resolution and the last-resort translation.
        # The reverse foreign keys let Django attach each prefetched row without
        # fetching it again. Detail, play and leaderboard still use full objects.
        games = games.only(
            "technical_id",
            "slug",
            "published_at",
            "estimated_play_minutes",
            "default_language",
            "mobile_support",
            "primary_genre__code",
            "current_version__supported_languages",
        )
        translations = translations.only(
            "game_id", "language__code", "slug", "name", "short_description", "description"
        )
        genres = genres.only("genre_id", "language__code", "name", "slug")
    return games.prefetch_related(
        Prefetch("translations", queryset=translations),
        Prefetch("primary_genre__translations", queryset=genres),
    )


def _fts_config(language_code: str) -> str:
    configured = (
        Language.objects.filter(code=language_code).values_list("fts_config", flat=True).first()
    )
    return configured or "simple"


def _apply_context_filters(queryset: QuerySet[Game], filters: CatalogFilters) -> QuerySet[Game]:
    """Apply the non-search filters shared by the grid and the fallback."""
    if filters.genre:
        queryset = queryset.filter(
            Q(primary_genre__code=filters.genre) | Q(additional_genres__code=filters.genre)
        ).distinct()
    if filters.language:
        # The catalog filter follows the same package-language basis as the
        # localization badge: supported_languages ∩ active site languages.
        queryset = queryset.filter(
            current_version__supported_languages__contains=[filters.language]
        )
    if filters.tags:
        queryset = queryset.filter(tags__code__in=filters.tags).distinct()
    if filters.mobile:
        queryset = queryset.filter(mobile_support=True)
    if filters.duration:
        minimum, maximum = DURATION_BUCKETS[filters.duration]
        queryset = queryset.filter(
            estimated_play_minutes__gte=minimum,
            estimated_play_minutes__lte=maximum,
        )
    return queryset


def filter_games(filters: CatalogFilters, language_code: str = "en") -> QuerySet[Game]:
    queryset = _apply_context_filters(published_games(for_cards=True), filters)
    if filters.q:
        query = filters.q
        if len(query) >= SEARCH_MIN_QUERY_LENGTH:
            config = _fts_config(language_code)
            stored_query = SearchQuery(query, config="simple", search_type="websearch")
            # Search translations in subqueries so the outer Game queryset
            # never joins translations. Joined FTS/trigram annotations make
            # DISTINCT ineffective: each translation row contributes a
            # different score, so one game is returned many times and
            # paginated repeatedly. The dynamic channel preserves the
            # Language.fts_config stemming/stopword behaviour required by the
            # specification; the stored vector stays the simple unaccented
            # index.
            matching_translations = GameTranslation.objects.filter(
                Q(search_vector=stored_query)
                | Q(name__icontains=query)
                | Q(short_description__icontains=query)
                | Q(description__icontains=query)
            )
            dynamic_vector = (
                SearchVector(Unaccent("name"), weight="A", config=config)
                + SearchVector(Unaccent("short_description"), weight="B", config=config)
                + SearchVector(Unaccent("description"), weight="C", config=config)
            )
            dynamic_translations = GameTranslation.objects.annotate(search=dynamic_vector).filter(
                search=SearchQuery(query, config=config, search_type="websearch")
            )
            similar_translations = GameTranslation.objects.annotate(
                similarity=TrigramSimilarity("name", query)
            ).filter(similarity__gt=0.2)
            queryset = queryset.filter(
                Q(pk__in=matching_translations.values("game_id"))
                | Q(pk__in=dynamic_translations.values("game_id"))
                | Q(pk__in=similar_translations.values("game_id"))
            )
        else:
            queryset = queryset.none()
    if filters.q and len(filters.q) >= SEARCH_MIN_QUERY_LENGTH:
        rank_subquery = (
            GameTranslation.objects.filter(game=OuterRef("pk"))
            .annotate(rank=SearchRank(F("search_vector"), stored_query))
            .order_by("-rank")
            .values("rank")[:1]
        )
        queryset = queryset.annotate(
            rank=Coalesce(
                Subquery(rank_subquery, output_field=FloatField()),
                Value(0.0),
                output_field=FloatField(),
            )
        )
        if filters.sort not in {SORT_OLD, SORT_POPULAR, SORT_RATING, SORT_VOTES}:
            return queryset.order_by("-rank", "-published_at", "-id")
    if filters.sort in {SORT_RATING, SORT_VOTES}:
        wr_score, vote_count = _rating_sort_annotations()
        queryset = queryset.annotate(
            rating_wr_score=wr_score,
            rating_vote_count=vote_count,
        )
        if filters.sort == SORT_RATING:
            return queryset.order_by("-rating_wr_score", "-rating_vote_count", "id")
        return queryset.order_by("-rating_vote_count", "-rating_wr_score", "id")
    if filters.sort == SORT_POPULAR:
        wr_score, _ = _rating_sort_annotations()
        return queryset.annotate(
            popularity_30d=popularity_subquery(),
            rating_wr_score=wr_score,
        ).order_by("-popularity_30d", "-rating_wr_score", "id")
    if filters.sort == SORT_OLD:
        return queryset.order_by("published_at", "id")
    return queryset.order_by("-published_at", "-id")


def search_fallback_required(filters: CatalogFilters, total_results: int) -> bool:
    """Popular suggestions are shown only for a >=2-char search with no matches.

    ``total_results`` is the count *after* every active filter (genre, tags,
    duration, mobile and sort) has been applied, so the fallback never masks a
    filtered result set that is actually non-empty.
    """
    return total_results == 0 and len(filters.q) >= SEARCH_MIN_QUERY_LENGTH


def popular_games(
    limit: int = HOME_BLOCK_LIMIT, *, filters: CatalogFilters | None = None
) -> QuerySet[Game]:
    """Top published games by 30-day popularity for the home block (§2.8).

    Reuses the ``popular`` catalog ordering (popularity ↓, WR ↓, id ↑) and
    keeps only games that actually earned credit in the window. When
    ``filters`` is given, its non-search filters (genre, language, tags,
    mobile, duration) also constrain the suggestions.
    """
    queryset = published_games(for_cards=True)
    if filters is not None:
        queryset = _apply_context_filters(queryset, filters)
    wr_score, _ = _rating_sort_annotations()
    return (
        queryset.annotate(popularity_30d=popularity_subquery(), rating_wr_score=wr_score)
        .filter(popularity_30d__gt=0)
        .order_by("-popularity_30d", "-rating_wr_score", "id")[:limit]
    )


def top_rated_games(
    limit: int = HOME_BLOCK_LIMIT, *, min_votes: int | None = None
) -> QuerySet[Game]:
    """Top published games by WR that meet the minimum vote threshold (§2.8/§2.9).

    The threshold defaults to ``RATING_WR_M`` (``v >= m``), i.e. 20 votes with
    the shipped settings.
    """
    threshold = int(settings.RATING_WR_M) if min_votes is None else min_votes
    wr_score, vote_count = _rating_sort_annotations()
    return (
        published_games(for_cards=True)
        .annotate(rating_wr_score=wr_score, rating_vote_count=vote_count)
        .filter(rating_vote_count__gte=threshold)
        .order_by("-rating_wr_score", "-rating_vote_count", "id")[:limit]
    )


def localized_translation(game: Game, language_code: str) -> GameTranslation | None:
    translations = list(game.translations.all())
    for translation in translations:
        if translation.language.code == language_code:
            return translation
    for translation in translations:
        if translation.language.code == "en":
            return translation
    return translations[0] if translations else None


def _card_cover(
    asset: GameAsset | None, language_code: str, fallback_alt: str
) -> dict[str, Any] | None:
    """Return a usable 16:9 cover or ``None`` when no readable file exists.

    A row whose file is missing must not produce a broken image: the card
    falls back to the neutral placeholder instead.
    """
    if asset is None or not asset.file or not asset.file.name:
        return None
    try:
        available = bool(asset.file.storage.exists(asset.file.name))
        url = asset.file.url if available else ""
    except OSError, ValueError, SuspiciousFileOperation:
        return None
    if not available or not url:
        return None
    alt = asset.alt if isinstance(asset.alt, dict) else {}
    raw_alt = alt.get(language_code) or alt.get("en")
    localized_alt = raw_alt if isinstance(raw_alt, str) and raw_alt.strip() else fallback_alt
    return {
        "url": url,
        "width": asset.width or 640,
        "height": asset.height or 360,
        "alt": localized_alt,
    }


def card_items(
    games: Iterable[Game],
    language_code: str,
    active_language_codes: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Карточки каталога; покрытие считается, когда передан список языков."""
    game_list = list(games)
    ratings = rating_summaries(game.pk for game in game_list)
    popularity = popularity_counts(game.pk for game in game_list)
    covers: dict[Any, GameAsset] = {}
    if game_list:
        # One batched cover lookup; never a per-card query.
        for asset in GameAsset.objects.filter(
            game_id__in=[game.pk for game in game_list],
            type=GameAsset.TYPE_COVER,
        ).order_by("game_id", "sort_order"):
            covers.setdefault(asset.game_id, asset)
    localization_codes = tuple(active_language_codes) if active_language_codes is not None else None
    items: list[dict[str, Any]] = []
    for game in game_list:
        rating = ratings[game.pk]
        localized_genres = _localized_genres([game.primary_genre], language_code)
        translation = localized_translation(game, language_code)
        fallback_alt = translation.name if translation is not None else str(game.technical_id)
        items.append(
            {
                "game": game,
                "translation": translation,
                "cover": _card_cover(covers.get(game.pk), language_code, fallback_alt),
                "duration_bucket": duration_bucket(game.estimated_play_minutes),
                "primary_genre_name": (
                    localized_genres[0]["name"] if localized_genres else game.primary_genre.code
                ),
                "rating_average": rating["average"],
                "rating_count": rating["count"],
                "popularity": popularity.get(game.pk, 0),
                "localization": (
                    localization_coverage(game, localization_codes, requested=language_code)
                    if localization_codes is not None
                    else None
                ),
            }
        )
    return items


def _localized_term(
    translations: Iterable[GenreTranslation | TagTranslation], language_code: str
) -> tuple[str, str]:
    """Localized name/slug for one genre or tag.

    Prefer the requested language, then English, independently for each term.
    """
    rows = list(translations)
    chosen: GenreTranslation | TagTranslation | None = None
    for translation in rows:
        if translation.language.code == language_code and str(translation.name).strip():
            chosen = translation
            break
    if chosen is None:
        for translation in rows:
            if translation.language.code == "en" and str(translation.name).strip():
                chosen = translation
                break
    if chosen is None:
        return "", ""
    return str(chosen.name).strip(), str(chosen.slug)


def _localized_genres(genres: Iterable[Genre], language_code: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for genre in genres:
        name, slug = _localized_term(genre.translations.all(), language_code)
        if not name:
            # Raw codes are never rendered as display names.
            continue
        items.append({"code": str(genre.code), "name": name, "slug": slug or str(genre.code)})
    return items


def _localized_tags(tags: Iterable[Tag], language_code: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for tag in tags:
        name, _slug = _localized_term(tag.translations.all(), language_code)
        if not name:
            continue
        items.append({"code": str(tag.code), "name": name})
    return items


def _avoid_shadowed_slugs(options: Iterable[dict[str, str]], local_slugs: dict[str, str]) -> None:
    # Slugs are unique per language. If a local route shadows another
    # genre's English slug, the template links by stable filter code.
    for option in options:
        local_code = local_slugs.get(option["slug"].casefold())
        if local_code is not None and local_code != option["code"]:
            option["slug"] = ""


def game_taxonomy(game: Game, language_code: str) -> dict[str, Any]:
    """Localized primary/additional genres and tags for the game detail page."""
    extra = list(game.additional_genres.all())
    primary = _localized_genres([game.primary_genre], language_code)
    additional = _localized_genres(extra, language_code)
    if language_code != "en":
        # The detail view prefetches translations. Only fallback links can
        # collide, and all their potential conflicts fit in one lookup.
        local = {
            str(genre.code)
            for genre in [game.primary_genre, *extra]
            for t in genre.translations.all()
            if t.language.code == language_code and t.name.strip()
        }
        options = primary + additional
        fallback = [item["slug"] for item in options if item["code"] not in local]
        if fallback:
            routes = GenreTranslation.objects.filter(
                language__code=language_code, slug__in=fallback
            ).values_list("slug", "genre__code")
            _avoid_shadowed_slugs(options, {slug.casefold(): code for slug, code in routes})
    return {
        "primary_genre": primary[0] if primary else None,
        "additional_genres": additional,
        "tags": _localized_tags(game.tags.all(), language_code),
    }


def tag_options(language_code: str) -> list[dict[str, str]]:
    rows = (
        TagTranslation.objects.filter(language__code__in=[language_code, "en"])
        .order_by("tag__code")
        .values_list("tag__code", "language__code", "name")
    )
    names: dict[str, str] = {}
    for code, language, name in rows:
        if name.strip() and (code not in names or language == language_code):
            names[code] = name.strip()
    return [{"code": code, "name": name} for code, name in names.items()]


def genre_options(language_code: str) -> list[dict[str, str]]:
    rows = (
        GenreTranslation.objects.filter(language__code__in=[language_code, "en"])
        .order_by("genre__sort_order", "genre__code")
        .values_list("genre__code", "language__code", "name", "slug")
    )
    options: dict[str, dict[str, str]] = {}
    local_slugs: dict[str, str] = {}
    for code, language, name, slug in rows:
        if language == language_code:
            local_slugs[slug.casefold()] = code
        if name.strip() and (code not in options or language == language_code):
            options[code] = {"code": code, "name": name.strip(), "slug": slug}

    _avoid_shadowed_slugs(options.values(), local_slugs)
    return list(options.values())
