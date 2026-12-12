"""Shared bounds for score.schemaVersion (BA-GAME-2.2 §4).

The database column is PostgreSQL SMALLINT, so the validator and importer
must agree on the inclusive 1..32767 range. Integral JSON floats are accepted
for compatibility with JSON Schema's mathematical integer definition; bool,
non-integral floats, strings and null are not.
"""

from __future__ import annotations

SCORE_SCHEMA_VERSION_MIN = 1
SCORE_SCHEMA_VERSION_MAX = 32767


def normalize_score_schema_version(value: object) -> int | None:
    """Return an in-range integer, or ``None`` for an invalid value."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        normalized = value
    elif isinstance(value, float) and value.is_integer():
        normalized = int(value)
    else:
        return None
    if SCORE_SCHEMA_VERSION_MIN <= normalized <= SCORE_SCHEMA_VERSION_MAX:
        return normalized
    return None


__all__ = [
    "SCORE_SCHEMA_VERSION_MAX",
    "SCORE_SCHEMA_VERSION_MIN",
    "normalize_score_schema_version",
]
