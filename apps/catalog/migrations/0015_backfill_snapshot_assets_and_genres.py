"""Backfill snapshot asset hashes and additional-genre relations.

The original snapshot migration copied asset files but left ``sha256`` empty
and did not populate ``GameVersionGenre``. Existing full snapshots need both
before DB-level immutability is enabled.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from django.db import migrations


def forward(apps, schema_editor):
    Asset = apps.get_model("catalog", "GameVersionAsset")
    Catalog = apps.get_model("catalog", "GameVersionCatalog")
    Version = apps.get_model("catalog", "GameVersion")
    GameGenre = apps.get_model("catalog", "GameGenre")
    VersionGenre = apps.get_model("catalog", "GameVersionGenre")

    for asset in Asset.objects.all().iterator():
        if asset.sha256 and len(asset.sha256) == 64:
            continue
        if not asset.file:
            continue
        try:
            data = Path(asset.file.path).read_bytes()
        except (OSError, ValueError, NotImplementedError):
            continue
        Asset.objects.filter(pk=asset.pk).update(
            sha256=hashlib.sha256(data).hexdigest(),
            bytes=len(data) if not asset.bytes else asset.bytes,
        )

    for catalog in Catalog.objects.filter(legacy_snapshot=False).iterator():
        version = Version.objects.filter(pk=catalog.version_id).first()
        if version is None:
            continue
        for link in GameGenre.objects.filter(game_id=version.game_id):
            VersionGenre.objects.get_or_create(
                version_id=version.pk,
                genre_id=link.genre_id,
            )


def reverse(apps, schema_editor):
    # Backfilled data is evidence; do not mutate it on reverse.
    return


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0014_backfill_version_snapshots"),
    ]

    operations = [
        migrations.RunPython(forward, reverse),
    ]
