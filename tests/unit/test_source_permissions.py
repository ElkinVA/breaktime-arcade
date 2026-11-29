"""Guard against source files becoming unreadable to the container user.

The dev-lite web container runs as UID 10001 while the checkout is owned by the
host user. A source file left at mode 600 makes Python imports fail with
``PermissionError`` and takes the public site down, even though git tracks the
normal 100644 mode. Keep this invariant explicit so an editor/agent that
creates a file with a restrictive umask is caught by the normal test gate.
"""

from __future__ import annotations

import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
READABLE_ROOTS = ("apps", "config", "templates", "static/src", "tests")
SKIP_PARTS = {"__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache"}


def _source_files() -> list[Path]:
    files: list[Path] = []
    for root_name in READABLE_ROOTS:
        root = ROOT / root_name
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            if path.is_file() and path.suffix != ".pyc":
                files.append(path)
    return files


def test_source_files_are_readable_by_non_owner() -> None:
    unreadable = [
        str(path.relative_to(ROOT))
        for path in _source_files()
        if stat.S_IMODE(path.stat().st_mode) & stat.S_IROTH == 0
    ]

    assert unreadable == [], (
        "source files are not world-readable; the dev-lite container runs as "
        f"UID 10001 and cannot import them: {unreadable[:20]}"
    )
