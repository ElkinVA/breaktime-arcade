"""Shared browser-E2E isolation.

Every Playwright context starts without a guest identity, so the first session
request lands in the rate-limit fallback bucket for the shared Docker source
address. A full suite legitimately exceeds that bucket even though each test
stays well inside the product limits. Reset the dedicated throttle cache before
each test so buckets cannot leak from one test into the next; the product rate
limits themselves stay enabled for every request inside a test.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLEAR_THROTTLE = "from django.core.cache import caches; caches['throttle'].clear()"


def _clear_throttle_cache() -> None:
    docker = shutil.which("docker")
    if docker is None:
        return
    subprocess.run(  # noqa: S603 - fixed local dev stack fixture
        [
            docker,
            "compose",
            "-f",
            "compose.yml",
            "-f",
            "compose.dev-lite.yml",
            "exec",
            "-T",
            "web",
            "python",
            "manage.py",
            "shell",
            "-c",
            CLEAR_THROTTLE,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.fixture(autouse=True)
def isolate_rate_limit_buckets() -> Iterator[None]:
    if os.environ.get("BA_E2E") == "1":
        _clear_throttle_cache()
    yield
