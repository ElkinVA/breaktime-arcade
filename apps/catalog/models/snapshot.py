"""Immutable version-scoped catalog snapshot.

A candidate version owns this private snapshot until publication. Active
``Game``/``GameTranslation``/``GameAsset``/relations remain the public
projection and are materialized from a snapshot only by the publication path.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.fields import UUID7, CitextField
from apps.core.ids import uuid7
from apps.core.storage import CandidateAssetStorage


class ImmutableSnapshotModel(models.Model):
    """Reject content changes after the first snapshot save."""

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            update_fields = kwargs.get("update_fields")
            catalog_hash = getattr(self, "catalog_hash", None)
            if update_fields == ["catalog_hash"] and catalog_hash is not None:
                manager = self._meta.default_manager
                previous = (
                    manager.filter(pk=self.pk).values_list("catalog_hash", flat=True).first()
                    if manager is not None
                    else None
                )
                if previous == "":
                    # The legacy data migration fills the initial catalog hash
                    # after creating the row; all later content updates remain
                    # forbidden.
                    super().save(*args, **kwargs)
                    return
            raise ValidationError(
                "Version snapshot rows are immutable",
                code="snapshot_immutable",
            )
        super().save(*args, **kwargs)


class GameVersionCatalog(ImmutableSnapshotModel):
    """Package-derived metadata for one immutable GameVersion."""

    version = models.OneToOneField(
        "catalog.GameVersion",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="catalog",
    )
    primary_genre = models.ForeignKey("catalog.Genre", on_delete=models.PROTECT)
    mobile_support = models.BooleanField(default=True)
    orientation = models.CharField(max_length=16, default="any")
    estimated_play_minutes = models.PositiveSmallIntegerField(default=5)
    min_session_seconds = models.PositiveIntegerField(default=15)
    max_session_seconds = models.PositiveIntegerField(default=1800)
    pause_on_blur = models.BooleanField(default=True)
    default_language = models.CharField(max_length=8, default="en")
    accent_color = models.CharField(max_length=7, default="#39ff88")
    capabilities = models.JSONField(default=dict, blank=True)
    verification_profile = models.JSONField(default=dict, blank=True)
    leaderboard_enabled = models.BooleanField(default=True)
    score_type = models.CharField(max_length=16, default="integer")
    score_unit = models.CharField(max_length=16, default="points")
    score_direction = models.CharField(max_length=32, default="higher_is_better")
    score_min_value = models.IntegerField(default=0)
    score_max_value = models.IntegerField(default=100000)
    score_schema_version = models.PositiveSmallIntegerField(default=1)
    credits = models.JSONField(default=list, blank=True)
    catalog_hash = models.CharField(max_length=64)
    legacy_snapshot = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "catalog_game_version_catalog"
        verbose_name = "Каталог версии игры"
        verbose_name_plural = "Каталоги версий игр"

    def __str__(self) -> str:
        return f"{self.version}"


class GameVersionTranslation(ImmutableSnapshotModel):
    """Package-derived localized card/SEO data for one version."""

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    version = models.ForeignKey(
        "catalog.GameVersion",
        on_delete=models.CASCADE,
        related_name="catalog_translations",
    )
    language = models.ForeignKey("i18n.Language", on_delete=models.CASCADE)
    name = models.CharField(max_length=128)
    slug = CitextField(max_length=128)
    short_description = models.CharField(max_length=160)
    description = models.TextField(max_length=1600)
    instructions = models.TextField(max_length=600, blank=True)
    controls = models.TextField(max_length=400, blank=True)
    seo_title = models.CharField(max_length=60, blank=True)
    seo_description = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "catalog_game_version_translation"
        constraints = [
            models.UniqueConstraint(
                fields=["version", "language"],
                name="uq_game_version_translation_language",
            )
        ]
        verbose_name = "Перевод версии игры"
        verbose_name_plural = "Переводы версий игр"

    def __str__(self) -> str:
        return f"{self.version} [{self.language_id}]"


class GameVersionGenre(ImmutableSnapshotModel):
    """Additional genre in a version snapshot."""

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    version = models.ForeignKey(
        "catalog.GameVersion",
        on_delete=models.CASCADE,
        related_name="catalog_genres",
    )
    genre = models.ForeignKey("catalog.Genre", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "catalog_game_version_genre"
        constraints = [
            models.UniqueConstraint(
                fields=["version", "genre"],
                name="uq_game_version_genre",
            )
        ]

    def __str__(self) -> str:
        return f"{self.version}:{self.genre_id}"


class GameVersionTag(ImmutableSnapshotModel):
    """Tag in a version snapshot."""

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    version = models.ForeignKey(
        "catalog.GameVersion",
        on_delete=models.CASCADE,
        related_name="catalog_tags",
    )
    tag = models.ForeignKey("catalog.Tag", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "catalog_game_version_tag"
        constraints = [
            models.UniqueConstraint(
                fields=["version", "tag"],
                name="uq_game_version_tag",
            )
        ]

    def __str__(self) -> str:
        return f"{self.version}:{self.tag_id}"


class GameVersionAsset(ImmutableSnapshotModel):
    """Private cover/screenshot owned by a version snapshot."""

    TYPE_COVER = "cover"
    TYPE_SCREENSHOT = "screenshot"
    TYPE_CHOICES = [
        (TYPE_COVER, "Обложка"),
        (TYPE_SCREENSHOT, "Скриншот"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    version = models.ForeignKey(
        "catalog.GameVersion",
        on_delete=models.CASCADE,
        related_name="catalog_assets",
    )
    type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    file = models.FileField(storage=CandidateAssetStorage(), upload_to="version-assets/")
    alt = models.JSONField(default=dict, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    bytes = models.PositiveIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "catalog_game_version_asset"
        ordering = ["sort_order"]
        verbose_name = "Ассет версии игры"
        verbose_name_plural = "Ассеты версий игр"

    def __str__(self) -> str:
        return f"{self.version} {self.type} #{self.sort_order}"
