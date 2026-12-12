"""Refresh the snapshot UPDATE guard for databases that applied 0016 early."""

from __future__ import annotations

from django.db import migrations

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


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0016_snapshot_update_guard"),
    ]

    operations = [
        migrations.RunSQL(FUNCTION, migrations.RunSQL.noop),
    ]
