"""Explicit test fixtures for versions that are already manually reviewed."""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Game, GameVersion, GameVersionCatalog
from apps.pipeline.services.review import (
    MANUAL_REVIEW_CHECKLIST,
    V_MANUAL_REVIEW_ALREADY_COMPLETE,
    record_manual_review,
)


def mark_reviewed(
    version: GameVersion,
    *,
    reviewer: User | None = None,
    reviewed_at: datetime | None = None,
) -> GameVersion:
    """Mark a test-created version reviewed through the real review service."""
    reviewer = reviewer or User.objects.filter(is_staff=True).first()
    if reviewer is None:
        reviewer, _created = User.objects.get_or_create(
            login="publish-reviewer",
            defaults={"is_staff": True, "is_active": True},
        )
        changed: list[str] = []
        if not reviewer.is_staff:
            reviewer.is_staff = True
            changed.append("is_staff")
        if not reviewer.is_active:
            reviewer.is_active = True
            changed.append("is_active")
        if changed:
            reviewer.save(update_fields=changed)
    result = record_manual_review(
        version,
        reviewer=reviewer,
        checklist={key: True for key, _label in MANUAL_REVIEW_CHECKLIST},
        now=reviewed_at or timezone.now(),
    )
    if not result.ok and result.reason != V_MANUAL_REVIEW_ALREADY_COMPLETE:
        raise AssertionError(f"review fixture rejected: {result.reason}")
    version.refresh_from_db()
    return version


def attach_snapshot(version: GameVersion, game: Game) -> GameVersionCatalog:
    """Attach a complete snapshot to a directly created test version.

    Production versions are always created by the ZIP import with an immutable
    snapshot. Tests that build ``GameVersion`` rows directly must model that
    invariant, otherwise publication/rollback correctly fail closed with
    ``V_SNAPSHOT_HASH_MISSING``.

    The snapshot mirrors the current active projection: catalog metadata,
    additional genres, tags and translations. Direct-version tests do not model
    package assets, so the snapshot has an empty asset set.
    """
    from apps.catalog.models import (
        GameVersionCatalog,
        GameVersionGenre,
        GameVersionTag,
        GameVersionTranslation,
    )
    from apps.pipeline.services.snapshot import GAME_METADATA_FIELDS, _save_catalog_hash

    values = {
        field: getattr(game, field) for field in GAME_METADATA_FIELDS if field != "primary_genre"
    }
    catalog = GameVersionCatalog.objects.create(
        version=version,
        primary_genre=game.primary_genre,
        **values,
    )
    for link in game.genre_links.all():
        GameVersionGenre.objects.get_or_create(version=version, genre_id=link.genre_id)
    for link in game.tag_links.all():
        GameVersionTag.objects.get_or_create(version=version, tag_id=link.tag_id)
    for active in game.translations.select_related("language"):
        GameVersionTranslation.objects.create(
            version=version,
            language=active.language,
            name=active.name,
            slug=active.slug,
            short_description=active.short_description,
            description=active.description,
            instructions=active.instructions,
            controls=active.controls,
            seo_title=active.seo_title,
            seo_description=active.seo_description,
        )
    _save_catalog_hash(catalog)
    return catalog
