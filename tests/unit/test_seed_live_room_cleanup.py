"""Regression test for idempotent partial Live Room E2E cleanup."""

from __future__ import annotations

import importlib
import json
from pathlib import Path


def test_cleanup_accepts_source_only_state(tmp_path: Path) -> None:
    module = importlib.import_module("tests.e2e.seed_live_room")
    source = tmp_path / "source"
    runtime = tmp_path / "runtime"
    package = tmp_path / "package.zip"
    source.mkdir()
    runtime.mkdir()
    package.write_bytes(b"fixture")
    state = tmp_path / "state.json"
    state.write_text(
        json.dumps(
            {
                "technical_id": "e2elivepartial",
                "source_path": str(source),
                "runtime_path": str(runtime),
                "package_path": str(package),
            }
        ),
        encoding="utf-8",
    )

    module.cleanup(state)
    module.cleanup(state)

    assert not state.exists()
    assert not source.exists()
    assert not runtime.exists()
    assert not package.exists()
