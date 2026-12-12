"""score.schemaVersion bounds shared by validator and importer."""

from __future__ import annotations

import pytest

from apps.pipeline.validation.score import (
    SCORE_SCHEMA_VERSION_MAX,
    SCORE_SCHEMA_VERSION_MIN,
    normalize_score_schema_version,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (SCORE_SCHEMA_VERSION_MIN, 1),
        (SCORE_SCHEMA_VERSION_MAX, 32767),
        (1.0, 1),
        (32767.0, 32767),
        (2, 2),
        (0, None),
        (-1, None),
        (32768, None),
        (1.5, None),
        ("2", None),
        (True, None),
        (None, None),
    ],
)
def test_normalize_score_schema_version(value: object, expected: int | None) -> None:
    assert normalize_score_schema_version(value) == expected
