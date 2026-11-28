# ruff: noqa: T201
"""Archive/clean the test-only ``probe`` game after browser E2E.

This helper is deliberately test-only. It never touches a product game: the
probe command is DEBUG-gated, its technical id is fixed, and the Game row is
archived rather than physically deleted because ``catalog_game`` has a
permanent DELETE trigger. Runtime/version/session artifacts are removed so a
completed E2E run leaves no published probe in the dev catalog.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
from pathlib import Path

import django

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from django.conf import settings  # noqa: E402

from apps.catalog.models import (  # noqa: E402
    Game,
    GameAsset,
    GameGenre,
    GameTag,
    GameTranslation,
    GameVersion,
    Genre,
)
from apps.gameplay.models import (  # noqa: E402
    GameDailyStats,
    GamePlayCredit,
    GameResult,
    GameSession,
    LeaderboardEntry,
)
from apps.pipeline.services.artifacts import (  # noqa: E402
    ensure_root,
    package_path,
    runtime_path,
)
from apps.ratings.models import GameRatingAggregate, GameRatingVote  # noqa: E402
from apps.rooms.models import Room, RoomCreateRequest  # noqa: E402

PROBE_ID = "probe"


def cleanup() -> None:
    if not settings.DEBUG:
        raise RuntimeError("probe_fixture cleanup is dev-only")
    game = Game.objects.filter(technical_id=PROBE_ID).first()
    if game is None:
        print("PROBE_CLEANUP=absent")
        return
    rooms = list(Room.objects.filter(game=game).values_list("id", flat=True))
    if rooms:
        RoomCreateRequest.objects.filter(room_id__in=rooms).delete()
        Room.objects.filter(pk__in=rooms).delete()
    LeaderboardEntry.objects.filter(game=game).delete()
    sessions = GameSession.objects.filter(game=game)
    GameResult.objects.filter(session__in=sessions).delete()
    sessions.delete()
    GamePlayCredit.objects.filter(game=game).delete()
    GameDailyStats.objects.filter(game=game).delete()
    GameRatingVote.objects.filter(game=game).delete()
    GameRatingAggregate.objects.filter(game=game).delete()
    runtime_label = game.host_label.split(".", 1)[0]
    runtime_root = ensure_root(Path(settings.ZIP_PUBLIC_RUNTIME_ROOT))
    for version in game.versions.all():
        runtime = runtime_path(
            ensure_root(Path(settings.ZIP_PUBLIC_RUNTIME_ROOT)),
            version.runtime_hash,
            runtime_label,
        )
        if runtime.exists():
            shutil.rmtree(runtime)
        if runtime.exists():
            raise RuntimeError(f"probe runtime cleanup failed: {runtime}")
        if runtime.parent.is_dir() and not any(runtime.parent.iterdir()):
            runtime.parent.rmdir()
        package = package_path(
            ensure_root(Path(settings.ZIP_PIPELINE_STORAGE_ROOT)),
            version.package_hash,
        )
        with contextlib.suppress(OSError):
            package.unlink(missing_ok=True)
    probe_parent = runtime_root / runtime_label
    if probe_parent.is_dir() and not any(probe_parent.iterdir()):
        probe_parent.rmdir()
    GameTranslation.objects.filter(game=game).delete()
    for asset in GameAsset.objects.filter(game=game):
        with contextlib.suppress(OSError, ValueError):
            Path(asset.file.path).unlink(missing_ok=True)
        asset.delete()
    game.current_version = None
    game.save(update_fields=["current_version"])
    GameVersion.objects.filter(game=game).delete()
    fallback = Genre.objects.exclude(code=PROBE_ID).order_by("code").first()
    if fallback is not None:
        game.primary_genre = fallback
        game.save(update_fields=["primary_genre"])
    GameGenre.objects.filter(game=game).delete()
    GameTag.objects.filter(game=game).delete()
    game.status = Game.STATUS_ARCHIVED
    game.save(update_fields=["status"])
    genre = Genre.objects.filter(code=PROBE_ID).first()
    if (
        genre is not None
        and fallback is not None
        and not Game.objects.filter(primary_genre=genre).exclude(pk=game.pk).exists()
        and not GameGenre.objects.filter(genre=genre).exclude(game=game).exists()
    ):
        genre.delete()
    print("PROBE_CLEANUP=ok")


if __name__ == "__main__":
    cleanup()
