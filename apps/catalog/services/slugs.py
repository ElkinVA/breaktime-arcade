"""Slug history: permanent 301 redirects after a slug change (§2.4.1, §2.6).

``Game.slug`` and ``GameTranslation.slug`` are editable; every persisted change
keeps the previous value here so old public URLs can answer ``301`` instead of
``404``.  The module also resolves an old slug to a published game and builds
the canonical current-language detail URL.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.db import IntegrityError
from django.db.models import Case, Q, QuerySet, Value, When

from apps.catalog.constants import FALLBACK_LANGUAGE_CODE
from apps.catalog.models import Game, GameSlugHistory, GameTranslation


def _record(*, game_id: UUID, language_id: UUID | None, slug: str) -> None:
    normalized = str(slug)
    if not normalized:
        return
    lookup: dict[str, Any] = {"game_id": game_id, "slug": normalized}
    if language_id is None:
        lookup["language__isnull"] = True
    else:
        lookup["language_id"] = language_id
    try:
        GameSlugHistory.objects.get_or_create(**lookup)
    except IntegrityError:
        # A concurrent rename inserted the same history row between our
        # ``SELECT`` and ``INSERT``.  The unique constraint won the race, so
        # re-fetch the now-existing row instead of failing the slug change.
        GameSlugHistory.objects.get(**lookup)


def record_game_slug(game: Game, old_slug: str) -> None:
    """Remember a replaced language-neutral ``Game.slug``."""
    if game.pk is None:
        return
    _record(game_id=game.pk, language_id=None, slug=old_slug)


def record_translation_slug(translation: GameTranslation, old_slug: str) -> None:
    """Remember a replaced localized ``GameTranslation.slug``."""
    _record(
        game_id=translation.game_id,
        language_id=translation.language_id,
        slug=old_slug,
    )


def resolve_old_slug(slug: str, language_code: str) -> Game | None:
    """Return the published game whose history contains ``slug``.

    Language-neutral ``Game.slug`` entries apply to every language; localized
    entries only apply to their own language.  Only published games are
    returned, so a stale slug of a draft or hidden game still yields ``404``.
    """
    from apps.catalog.services.catalog import published_games

    return (
        published_games()
        .filter(
            Q(slug_history__language__isnull=True)
            | Q(slug_history__language__code=str(language_code).lower()),
            slug_history__slug=slug,
        )
        .order_by("-slug_history__created_at", "-slug_history__id")
        .first()
    )


def resolve_game_slug(games: QuerySet[Game], slug: str, language_code: str) -> Game | None:
    """A global portal address wins over localized aliases in the same path."""
    neutral = Q(slug=slug)
    local = Q(translations__slug=slug, translations__language__code=language_code)
    english = Q(translations__slug=slug, translations__language__code=FALLBACK_LANGUAGE_CODE)
    priority = Case(When(neutral, then=Value(0)), When(local, then=Value(1)), default=Value(2))
    match = games.filter(neutral | local | english).order_by(priority).first()
    if match is not None:
        return match
    # Older language switchers kept the original alias under a new prefix.
    # Preserve such bookmarks only if the alias identifies one published game.
    legacy = list(games.filter(translations__slug=slug).order_by("pk").distinct()[:2])
    return legacy[0] if len(legacy) == 1 else None


def public_game_slugs(
    games: Iterable[Game], language_codes: Iterable[str]
) -> dict[UUID, dict[str, str]]:
    """Build routable SEO links in bulk, including English fallback aliases.

    A translation is unique only within its language. A custom alias can be
    shadowed by a global slug, and a fallback can also be shadowed by a local
    alias. Only those two cases require a lookup outside the prefetched games.
    """
    codes = set(language_codes)
    result: dict[UUID, dict[str, str]] = {}
    aliases: dict[tuple[UUID, str], str] = {}
    fallback_codes: set[str] = set()
    for game in games:
        localized = {item.language.code.lower(): item.slug for item in game.translations.all()}
        choices: dict[str, str] = {}
        result[game.pk] = choices
        for code in codes:
            slug = localized.get(code) or localized.get(FALLBACK_LANGUAGE_CODE) or game.slug
            choices[code] = slug
            if slug.lower() != game.slug.lower():
                aliases[game.pk, code] = game.slug
                if not localized.get(code):
                    fallback_codes.add(code)
    if not aliases:
        return result

    candidates = {result[pk][code] for pk, code in aliases}
    reserved = {
        slug.lower()
        for slug in Game.objects.filter(
            status=Game.STATUS_PUBLISHED, slug__in=candidates
        ).values_list("slug", flat=True)
    }
    overrides = {
        (code.lower(), slug.lower()): owner
        for code, slug, owner in GameTranslation.objects.filter(
            game__status=Game.STATUS_PUBLISHED,
            language__code__in=fallback_codes,
            slug__in=candidates,
        ).values_list("language__code", "slug", "game_id")
    }
    for (pk, code), neutral in aliases.items():
        key = result[pk][code].lower()
        if key in reserved or overrides.get((code, key), pk) != pk:
            result[pk][code] = neutral
    return result


def canonical_game_path(game: Game, language_code: str) -> str:
    """Current canonical detail URL for a rename redirect."""
    code = str(language_code).lower()
    slug = public_game_slugs([game], [code])[game.pk][code]
    return f"/{code}/games/{slug}/"


__all__ = [
    "canonical_game_path",
    "public_game_slugs",
    "record_game_slug",
    "record_translation_slug",
    "resolve_game_slug",
    "resolve_old_slug",
]
