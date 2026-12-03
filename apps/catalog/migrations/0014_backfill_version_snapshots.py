"""Backfill immutable version snapshots for existing catalog rows.

The current active catalog is trustworthy only for the version that is
currently public. Historical versions receive a minimal ``legacy_snapshot``
row (manifest/default metadata, no invented translations/assets) and remain
rollback-limited. No active row, current_version, score, leaderboard or audit
data is changed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from django.db import migrations


def _hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _catalog_hash(catalog, translations) -> str:
    payload = {
        "catalog": {
            field: getattr(catalog, field)
            for field in (
                "mobile_support",
                "orientation",
                "estimated_play_minutes",
                "min_session_seconds",
                "max_session_seconds",
                "pause_on_blur",
                "default_language",
                "accent_color",
                "capabilities",
                "verification_profile",
                "leaderboard_enabled",
                "score_type",
                "score_unit",
                "score_direction",
                "score_min_value",
                "score_max_value",
                "score_schema_version",
                "credits",
            )
        },
        "primary_genre": str(catalog.primary_genre_id),
        "translations": [
            {
                "language": str(item.language_id),
                "name": item.name,
                "slug": item.slug,
                "short_description": item.short_description,
                "description": item.description,
                "instructions": item.instructions,
                "controls": item.controls,
                "seo_title": item.seo_title,
                "seo_description": item.seo_description,
            }
            for item in sorted(translations, key=lambda row: str(row.language_id))
        ],
    }
    return _hash(payload)


def forward(apps, schema_editor):
    Game = apps.get_model("catalog", "Game")
    GameVersion = apps.get_model("catalog", "GameVersion")
    GameTranslation = apps.get_model("catalog", "GameTranslation")
    GameAsset = apps.get_model("catalog", "GameAsset")
    GameGenre = apps.get_model("catalog", "GameGenre")
    GameTag = apps.get_model("catalog", "GameTag")
    Catalog = apps.get_model("catalog", "GameVersionCatalog")
    Translation = apps.get_model("catalog", "GameVersionTranslation")
    GenreLink = apps.get_model("catalog", "GameVersionGenre")
    TagLink = apps.get_model("catalog", "GameVersionTag")
    Asset = apps.get_model("catalog", "GameVersionAsset")
    CandidateStorage = None
    try:
        from apps.core.storage import CandidateAssetStorage

        CandidateStorage = CandidateAssetStorage
    except Exception:
        CandidateStorage = None

    for game in Game.objects.all().iterator():
        versions = list(GameVersion.objects.filter(game_id=game.pk).order_by("created_at", "id"))
        current_version_id = game.current_version_id
        if current_version_id is None and game.status in ("draft", "review") and versions:
            # Draft/review cards have no current pointer; the newest version is
            # the last import whose data is in the active projection, so it is
            # the only trustworthy full snapshot source.
            current_version_id = versions[-1].pk
        for version in versions:
            if Catalog.objects.filter(version_id=version.pk).exists():
                continue
            current = current_version_id == version.pk
            catalog = Catalog.objects.create(
                version_id=version.pk,
                primary_genre_id=game.primary_genre_id,
                mobile_support=game.mobile_support if current else True,
                orientation=game.orientation if current else "any",
                estimated_play_minutes=game.estimated_play_minutes if current else 5,
                min_session_seconds=game.min_session_seconds if current else 15,
                max_session_seconds=game.max_session_seconds if current else 1800,
                pause_on_blur=game.pause_on_blur if current else True,
                default_language=game.default_language if current else "en",
                accent_color=game.accent_color if current else "#39ff88",
                capabilities=game.capabilities if current else {},
                verification_profile=game.verification_profile if current else {},
                leaderboard_enabled=game.leaderboard_enabled if current else True,
                score_type=game.score_type if current else "integer",
                score_unit=game.score_unit if current else "points",
                score_direction=game.score_direction if current else "higher_is_better",
                score_min_value=game.score_min_value if current else 0,
                score_max_value=game.score_max_value if current else 100000,
                score_schema_version=game.score_schema_version if current else 1,
                credits=game.credits if current else [],
                catalog_hash="",
                legacy_snapshot=not current,
            )
            translations = []
            if current:
                for translation in GameTranslation.objects.filter(game_id=game.pk).select_related(
                    "language"
                ):
                    translations.append(
                        Translation.objects.create(
                            version_id=version.pk,
                            language_id=translation.language_id,
                            name=translation.name,
                            slug=translation.slug,
                            short_description=translation.short_description,
                            description=translation.description,
                            instructions=translation.instructions,
                            controls=translation.controls,
                            seo_title=translation.seo_title,
                            seo_description=translation.seo_description,
                        )
                    )
                for link in GameTag.objects.filter(game_id=game.pk):
                    TagLink.objects.create(version_id=version.pk, tag_id=link.tag_id)
                for link in GameGenre.objects.filter(game_id=game.pk):
                    GenreLink.objects.create(version_id=version.pk, genre_id=link.genre_id)
                for asset in GameAsset.objects.filter(game_id=game.pk):
                    file_name = ""
                    if asset.file and CandidateStorage is not None:
                        try:
                            source = Path(asset.file.path)
                            if source.is_file():
                                storage = CandidateStorage()
                                with source.open("rb") as handle:
                                    file_name = storage.save(
                                        f"version-assets/{version.pk}-{asset.type}-{asset.sort_order}{source.suffix}",
                                        handle,
                                    )
                        except OSError, ValueError, NotImplementedError:
                            file_name = ""
                    Asset.objects.create(
                        version_id=version.pk,
                        type=asset.type,
                        file=file_name,
                        alt=asset.alt,
                        sort_order=asset.sort_order,
                        width=asset.width,
                        height=asset.height,
                        bytes=asset.bytes,
                        sha256="",
                    )
            catalog.catalog_hash = _catalog_hash(catalog, translations)
            catalog.save(update_fields=["catalog_hash"])


def reverse(apps, schema_editor):
    # Source catalog rows are never modified; dropping the new tables is safe.
    return


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0013_gameversionasset_gameversioncatalog_gameversiongenre_and_more"),
    ]

    operations = [
        migrations.RunPython(forward, reverse),
    ]
