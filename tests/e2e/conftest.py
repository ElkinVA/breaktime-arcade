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
from collections.abc import Iterator

import pytest
from tests.e2e.fixture_utils import FixtureError, compose_exec

CLEAR_THROTTLE = "from django.core.cache import caches; caches['throttle'].clear()"


def _clear_throttle_cache() -> None:
    compose_exec(["python", "manage.py", "shell", "-c", CLEAR_THROTTLE])


@pytest.fixture(autouse=True)
def isolate_rate_limit_buckets() -> Iterator[None]:
    if os.environ.get("BA_E2E") == "1":
        try:
            _clear_throttle_cache()
        except FixtureError as exc:
            pytest.fail(str(exc), pytrace=False)
    yield
