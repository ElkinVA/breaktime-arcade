"""DB-level UPDATE guard for immutable version snapshots."""

from __future__ import annotations

from django.db import migrations

TABLES = (
    "catalog_game_version_catalog",
    "catalog_game_version_translation",
    "catalog_game_version_genre",
    "catalog_game_version_tag",
    "catalog_game_version_asset",
)

FUNCTION = """
CREATE OR REPLACE FUNCTION catalog_reject_snapshot_update()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_TABLE_NAME = 'catalog_game_version_catalog'
       AND (to_jsonb(OLD) ->> 'catalog_hash') = ''
       AND (to_jsonb(NEW) ->> 'catalog_hash') <> ''
       AND (to_jsonb(NEW) - 'catalog_hash') = (to_jsonb(OLD) - 'catalog_hash') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'version snapshot rows are immutable'
        USING ERRCODE = '23514';
END;
$$;
"""

TRIGGERS = "\n".join(
    f"""
DROP TRIGGER IF EXISTS {table}_immutable_update ON {table};
CREATE TRIGGER {table}_immutable_update
BEFORE UPDATE ON {table}
FOR EACH ROW EXECUTE FUNCTION catalog_reject_snapshot_update();
"""
    for table in TABLES
)

REVERSE = "\n".join(
    f"DROP TRIGGER IF EXISTS {table}_immutable_update ON {table};" for table in TABLES
) + "\nDROP FUNCTION IF EXISTS catalog_reject_snapshot_update();"


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0015_backfill_snapshot_assets_and_genres"),
    ]

    operations = [
        migrations.RunSQL(FUNCTION + TRIGGERS, REVERSE),
    ]
