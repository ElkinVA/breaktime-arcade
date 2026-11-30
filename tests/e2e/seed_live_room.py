# ruff: noqa: T201
"""Create/clean a disposable current-source Live Room game in the dev stack.

Run inside the ``web`` container::

    python tests/e2e/seed_live_room.py seed --state /tmp/live-seed.json

The seed goes through the real ZIP import and publish pipeline under a unique
technical id. ``--cleanup`` removes the exact runtime/package/media artifacts,
sessions/rooms and version, then archives the immutable Game row.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

import django

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from django.conf import settings  # noqa: E402
from django.utils import timezone  # noqa: E402

from apps.accounts.models import User  # noqa: E402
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
from apps.pipeline.services.importer import import_package  # noqa: E402
from apps.pipeline.services.publishing import publish_version  # noqa: E402
from apps.pipeline.services.review import (  # noqa: E402
    MANUAL_REVIEW_CHECKLIST,
    V_MANUAL_REVIEW_ALREADY_COMPLETE,
    record_manual_review,
)
from apps.rooms.models import Room, RoomCreateRequest  # noqa: E402

SOURCE = Path(settings.BASE_DIR) / "games-src" / "whos_undercover_live"


def _dev_reviewer() -> User:
    reviewer, _ = User.objects.get_or_create(
        login="e2e-reviewer",
        defaults={"is_staff": True},
    )
    if not reviewer.is_staff:
        reviewer.is_staff = True
        reviewer.save(update_fields=["is_staff"])
    return reviewer


def _source_copy(suffix: str) -> Path:
    target = Path(tempfile.gettempdir()) / f"ba-e2e-live-{suffix}"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(SOURCE, target)
    manifest_path = target / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["id"] = f"e2elive{suffix}"
    manifest["name"] = f"E2E Live Room {suffix}"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


def seed(state_path: Path) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    technical_id = f"e2elive{suffix}"
    source = _source_copy(suffix)
    package_file = source / f"{technical_id}.zip"
    package_hash = ""
    state_written = False
    try:
        subprocess.run(  # noqa: S603 - fixed local source packer
            [sys.executable, str(source / "pack.py"), "--output", str(package_file)],
            cwd=source,
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
        )
        package_bytes = package_file.read_bytes()
        package_hash = hashlib.sha256(package_bytes).hexdigest()
        result = import_package(package_bytes, original_filename=package_file.name)
        state: dict[str, str] = {
            "technical_id": technical_id,
            "package_hash": package_hash,
            "source_path": str(source),
            "created_at": timezone.now().isoformat(),
        }
        if result.game is not None:
            state.update(
                {
                    "game_id": str(result.game.pk),
                    "slug": result.game.slug,
                    "host_label": result.game.host_label,
                    "game_origin": f"{result.game.host_label}.games.test",
                }
            )
        if result.version is not None:
            runtime_dir = runtime_path(
                ensure_root(Path(settings.ZIP_PUBLIC_RUNTIME_ROOT)),
                result.version.runtime_hash,
                result.game.host_label if result.game is not None else technical_id,
            )
            package_artifact = package_path(
                ensure_root(Path(settings.ZIP_PIPELINE_STORAGE_ROOT)),
                package_hash,
            )
            state.update(
                {
                    "version_id": str(result.version.pk),
                    "runtime_hash": result.version.runtime_hash,
                    "runtime_path": str(runtime_dir),
                    "package_path": str(package_artifact),
                }
            )
        # Persist the partial lifecycle before validation/publish. If import
        # or publish fails, cleanup can still remove exactly these resources.
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        state_written = True
        if result.status == "rejected" or result.game is None or result.version is None:
            details = "; ".join(
                f"{item.code}: {item.message}" for item in result.report.diagnostics[:5]
            )
            raise RuntimeError(f"live-room import rejected: {details}")
        genre = Genre.objects.get(code="casual")
        if result.game.primary_genre_id != genre.id:
            result.game.primary_genre = genre
            result.game.save(update_fields=["primary_genre", "updated_at"])
        reviewed = record_manual_review(
            result.version,
            reviewer=_dev_reviewer(),
            checklist={key: True for key, _label in MANUAL_REVIEW_CHECKLIST},
        )
        if not reviewed.ok and reviewed.reason != V_MANUAL_REVIEW_ALREADY_COMPLETE:
            raise RuntimeError(f"live-room review fixture rejected: {reviewed.reason}")
        published = publish_version(result.game, result.version)
        if not published.ok:
            raise RuntimeError(f"live-room publish rejected: {published.reason}")
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print("LIVE_SEED=" + json.dumps(state))
        return state
    except Exception:
        if not state_written:
            state_path.write_text(
                json.dumps(
                    {
                        "technical_id": technical_id,
                        "package_hash": package_hash,
                        "source_path": str(source),
                        "created_at": timezone.now().isoformat(),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            state_written = True
        raise
    finally:
        if source.exists() and not state_written:
            shutil.rmtree(source, ignore_errors=True)


def cleanup(state_path: Path) -> None:
    if not state_path.exists():
        print("LIVE_CLEANUP=absent")
        return
    raw: dict[str, Any] = json.loads(state_path.read_text(encoding="utf-8"))
    game_id = raw.get("game_id")
    version_id = raw.get("version_id")
    game = Game.objects.filter(pk=game_id).first() if game_id else None
    if game is not None:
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
        for asset in GameAsset.objects.filter(game=game):
            with contextlib.suppress(OSError, ValueError):
                Path(asset.file.path).unlink(missing_ok=True)
            asset.delete()
        GameTranslation.objects.filter(game=game).delete()
        GameGenre.objects.filter(game=game).delete()
        GameTag.objects.filter(game=game).delete()
        game.current_version = None
        game.save(update_fields=["current_version"])
    if version_id:
        GameVersion.objects.filter(pk=version_id).delete()
    if game is not None:
        game.status = Game.STATUS_ARCHIVED
        game.save(update_fields=["status"])
    runtime_raw = raw.get("runtime_path")
    if runtime_raw:
        runtime = Path(runtime_raw)
        shutil.rmtree(runtime, ignore_errors=True)
        if runtime.parent.is_dir() and not any(runtime.parent.iterdir()):
            runtime.parent.rmdir()
    package_raw = raw.get("package_path")
    if package_raw:
        with contextlib.suppress(OSError):
            Path(package_raw).unlink(missing_ok=True)
    else:
        package_hash = raw.get("package_hash")
        if package_hash:
            package = package_path(
                ensure_root(Path(settings.ZIP_PIPELINE_STORAGE_ROOT)),
                package_hash,
            )
            with contextlib.suppress(OSError):
                package.unlink(missing_ok=True)
    source_raw = raw.get("source_path")
    if source_raw:
        shutil.rmtree(Path(source_raw), ignore_errors=True)
    state_path.unlink(missing_ok=True)
    print("LIVE_CLEANUP=ok")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("seed", "cleanup"))
    parser.add_argument("--state", required=True, type=Path)
    args = parser.parse_args()
    if args.action == "seed":
        seed(args.state)
    else:
        cleanup(args.state)


if __name__ == "__main__":
    main()
