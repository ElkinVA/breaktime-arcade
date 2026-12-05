"""Runtime-gate language bypass and bounded Redis cache settings."""

from __future__ import annotations

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory

from apps.i18n.middleware import LanguagePrefixMiddleware


def test_runtime_gate_skips_language_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fail_registry() -> list[str]:
        nonlocal called
        called = True
        raise AssertionError("registry must not run for the internal gate")

    monkeypatch.setattr(
        "apps.i18n.middleware.get_active_language_codes_for_routing",
        fail_registry,
    )
    middleware = LanguagePrefixMiddleware(lambda request: HttpResponse(status=204))
    response = middleware(RequestFactory().get("/internal/runtime-gate"))
    assert response.status_code == 204
    assert called is False


def test_other_internal_paths_still_use_language_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_registry() -> list[str]:
        raise AssertionError("registry should be called outside the exact gate path")

    monkeypatch.setattr(
        "apps.i18n.middleware.get_active_language_codes_for_routing",
        fail_registry,
    )
    middleware = LanguagePrefixMiddleware(lambda request: HttpResponse(status=204))
    with pytest.raises(AssertionError, match="registry should be called"):
        middleware(RequestFactory().get("/internal/other"))


def test_cache_socket_timeouts_are_bounded() -> None:
    for name in ("default", "throttle"):
        options = settings.CACHES[name]["OPTIONS"]
        assert options["SOCKET_CONNECT_TIMEOUT"] <= 2
        assert options["SOCKET_TIMEOUT"] <= 2
