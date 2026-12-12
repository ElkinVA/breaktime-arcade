"""Personal game records and verified playtime for the account cabinet (§2.10.4)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

from django.db.models import BigIntegerField, Case, F, QuerySet, When, Window
from django.db.models.functions import RowNumber

from apps.accounts.models import User
from apps.catalog.models import Game
from apps.catalog.services.catalog import localized_translation
from apps.gameplay.models import GameResult, LeaderboardEntry, UserGamePlaytime
from apps.i18n.middleware import get_active_languages
from apps.i18n.services import translate
from apps.leaderboards.services.queries import annotate_rank

__all__ = ["personal_game_records"]


def _seconds_formatter(language_code: str) -> Callable[[int | None], str | None]:
    """Build the playtime label once so rows do not re-query active languages."""
    languages = get_active_languages()
    current = next((language for language in languages if language.code == language_code), None)
    fallback = next((language for language in languages if language.code == "en"), None)
    if current is None:
        return lambda seconds: None

    def format_seconds(seconds: int | None) -> str | None:
        if seconds is None:
            return None
        translated = translate(
            "account",
            "playtime_seconds",
            current,
            params={"seconds": seconds},
            fallback=fallback,
        )
        return translated or f"{seconds} s"

    return format_seconds


def _is_better(
    game: Game,
    value: int,
    achieved_at: datetime,
    other_value: int,
    other_at: datetime,
) -> bool:
    """Compare two hidden candidates using the game's public direction."""
    if game.score_direction == "lower_is_better":
        return value < other_value or (value == other_value and achieved_at < other_at)
    return value > other_value or (value == other_value and achieved_at < other_at)


def _hidden_best_results(user: User) -> QuerySet[GameResult]:
    """Best hidden ``GameResult`` per game for the current epoch.

    ``LeaderboardEntry`` is unique per (game, epoch, user), but a user may have
    many ``GameResult`` rows. The window function keeps the profile query
    bounded to one hidden candidate per game while preserving the direction,
    ``created_at`` (the result's achieved-at timestamp) and id tie-break used
    for public results.

    These rows are owner-private and are not public PB candidates, so public
    admission gates (``leaderboard_enabled`` and ``leaderboard_only_verified``)
    are intentionally not applied here. The owner sees the best hidden result
    without a rank; public queries remain governed by their own filters.
    """
    return (
        GameResult.objects.filter(
            user=user,
            epoch=F("game__leaderboard_epoch"),
            game__status=Game.STATUS_PUBLISHED,
            is_public=False,
            is_quarantined=False,
            is_test=False,
        )
        .annotate(
            sort_value=Case(
                When(game__score_direction="lower_is_better", then=F("value")),
                default=-F("value"),
                output_field=BigIntegerField(),
            )
        )
        .annotate(
            row_number=Window(
                expression=RowNumber(),
                partition_by=[F("game_id")],
                order_by=[
                    F("sort_value").asc(),
                    F("created_at").asc(),
                    F("id").asc(),
                ],
            )
        )
        .filter(row_number=1)
        .select_related("game")
        .prefetch_related("game__translations__language")
    )


def personal_game_records(user: User, language_code: str) -> list[dict[str, Any]]:
    """Union of public/owner-hidden current-epoch records and verified playtime.

    A hidden result is visible only in this owner-scoped cabinet. It is marked
    ``visibility="hidden"`` and never receives a public rank. A public
    ``LeaderboardEntry`` remains the primary ``best_value`` when both a public
    entry and a hidden ``GameResult`` exist; the hidden value is exposed
    separately as ``hidden_best_value``. Only published current-epoch rows are
    considered. Rows are built from three queries with related games and
    translations prefetched, so the profile does not issue N+1 queries.
    """
    entries = annotate_rank(
        LeaderboardEntry.objects.filter(
            user=user,
            epoch=F("game__leaderboard_epoch"),
            game__status=Game.STATUS_PUBLISHED,
        )
        .select_related("game")
        .prefetch_related("game__translations__language")
    )
    playtimes = (
        UserGamePlaytime.objects.filter(user=user, game__status=Game.STATUS_PUBLISHED)
        .select_related("game")
        .prefetch_related("game__translations__language")
    )

    format_seconds = _seconds_formatter(language_code)
    records: dict[Any, dict[str, Any]] = {}
    for entry in entries:
        translation = localized_translation(entry.game, language_code)
        visibility = "public" if entry.is_public else "hidden"
        records[entry.game_id] = {
            "game": entry.game,
            "name": translation.name if translation is not None else entry.game.technical_id,
            "best_value": entry.value,
            "rank": cast(Any, entry).rank if entry.is_public else None,
            "achieved_at": entry.achieved_at,
            "visibility": visibility,
            "is_public": entry.is_public,
            "hidden_best_value": None,
            "hidden_achieved_at": None,
            "playtime_seconds": None,
            "playtime_display": None,
        }

    for playtime in playtimes:
        record = records.get(playtime.game_id)
        if record is not None:
            record["playtime_seconds"] = playtime.verified_seconds
            record["playtime_display"] = format_seconds(playtime.verified_seconds)
            continue
        translation = localized_translation(playtime.game, language_code)
        records[playtime.game_id] = {
            "game": playtime.game,
            "name": translation.name if translation is not None else playtime.game.technical_id,
            "best_value": None,
            "rank": None,
            "achieved_at": None,
            "visibility": None,
            "is_public": None,
            "hidden_best_value": None,
            "hidden_achieved_at": None,
            "playtime_seconds": playtime.verified_seconds,
            "playtime_display": format_seconds(playtime.verified_seconds),
        }

    for result in _hidden_best_results(user):
        record = records.get(result.game_id)
        if record is None:
            translation = localized_translation(result.game, language_code)
            records[result.game_id] = {
                "game": result.game,
                "name": (translation.name if translation is not None else result.game.technical_id),
                "best_value": result.value,
                "rank": None,
                "achieved_at": result.created_at,
                "visibility": "hidden",
                "is_public": False,
                "hidden_best_value": None,
                "hidden_achieved_at": None,
                "playtime_seconds": None,
                "playtime_display": None,
            }
            continue

        if record["visibility"] == "hidden":
            if _is_better(
                result.game,
                result.value,
                result.created_at,
                record["best_value"],
                record["achieved_at"],
            ):
                record["best_value"] = result.value
                record["achieved_at"] = result.created_at
            continue

        if record["visibility"] is None:
            record["best_value"] = result.value
            record["achieved_at"] = result.created_at
            record["visibility"] = "hidden"
            record["is_public"] = False
            continue

        # A public PB and a hidden result coexist. Keep the public PB as the
        # ranked row and expose the hidden value separately for the owner.
        record["hidden_best_value"] = result.value
        record["hidden_achieved_at"] = result.created_at

    return sorted(
        records.values(),
        key=lambda record: (record["name"].casefold(), record["game"].technical_id.casefold()),
    )
