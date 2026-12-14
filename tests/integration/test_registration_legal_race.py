from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from django.db import connections, transaction
from django.test import override_settings
from tests.integration.legal_helpers import draft_version, publish_version

from apps.accounts.models import User, UserLegalAcceptance
from apps.accounts.services.registration import (
    RegistrationStaleFormError,
    register_user,
)
from apps.content.models import LegalDocument, LegalDocumentVersion
from apps.content.services.legal import (
    issue_registration_snapshot,
    publish_legal_version,
    resolve_registration_versions,
)


def _register(login: str, legal_snapshot: str) -> User:
    return register_user(
        login=login,
        password="correct horse battery staple",
        nickname=login,
        age_confirmed=True,
        terms_accepted=True,
        privacy_accepted=True,
        legal_snapshot=legal_snapshot,
    )


@pytest.mark.django_db(transaction=True)
@override_settings(LEGAL_CRM_ENABLED=True, TERMS_VERSION="race-v1", PRIVACY_VERSION="race-p1")
def test_publish_wins_and_stale_registration_creates_no_rows(settings) -> None:
    publish_version("terms", "race-v1")
    publish_version("privacy", "race-p1")
    snapshot = issue_registration_snapshot()
    _document, draft = draft_version("terms", "race-v2")
    settings.TERMS_VERSION = "race-v2"

    locked = threading.Event()
    release = threading.Event()
    results: list[Any] = []

    def publish_worker() -> None:
        try:
            with transaction.atomic():
                LegalDocument.objects.select_for_update().get(code="terms")
                locked.set()
                if not release.wait(10):
                    raise RuntimeError("publish release timeout")
                publish_legal_version(draft)
            results.append("published")
        except Exception as exc:  # pragma: no cover - assertion reports it
            results.append(exc)
        finally:
            locked.set()
            connections["default"].close()

    def registration_worker() -> None:
        try:
            _register("race_publish_user", snapshot)
            results.append("registered")
        except RegistrationStaleFormError as exc:
            results.append(exc)
        except Exception as exc:  # pragma: no cover - assertion reports it
            results.append(exc)
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        publish_future = pool.submit(publish_worker)
        assert locked.wait(10)
        registration_future = pool.submit(registration_worker)
        assert registration_future is not None
        release.set()
        publish_future.result()
        registration_future.result()

    assert "published" in results
    assert any(isinstance(item, RegistrationStaleFormError) for item in results)
    assert User.objects.count() == 0
    assert UserLegalAcceptance.objects.count() == 0
    assert LegalDocumentVersion.objects.get(pk=draft.pk).status == "published"


@pytest.mark.django_db(transaction=True)
@override_settings(LEGAL_CRM_ENABLED=True, TERMS_VERSION="race-v1", PRIVACY_VERSION="race-p1")
def test_registration_wins_and_publish_waits(monkeypatch) -> None:
    publish_version("terms", "race-v1")
    publish_version("privacy", "race-p1")
    snapshot = issue_registration_snapshot()
    _document, draft = draft_version("terms", "race-v2")

    original_resolver = resolve_registration_versions
    locked = threading.Event()
    release = threading.Event()
    registration_result: list[Any] = []
    publish_result: list[Any] = []

    def holding_resolver(*, for_update: bool = False):
        versions = original_resolver(for_update=for_update)
        if for_update:
            locked.set()
            if not release.wait(10):
                raise RuntimeError("registration release timeout")
        return versions

    monkeypatch.setattr(
        "apps.accounts.services.registration.resolve_registration_versions",
        holding_resolver,
    )

    def registration_worker() -> None:
        try:
            registration_result.append(_register("race_register_user", snapshot))
        except Exception as exc:  # pragma: no cover - assertion reports it
            registration_result.append(exc)
        finally:
            locked.set()
            connections["default"].close()

    def publish_worker() -> None:
        try:
            publish_legal_version(draft)
            publish_result.append("published")
        except Exception as exc:  # pragma: no cover - assertion reports it
            publish_result.append(exc)
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        registration_future = pool.submit(registration_worker)
        assert locked.wait(10)
        publish_future = pool.submit(publish_worker)
        release.set()
        registration_future.result()
        publish_future.result()

    assert isinstance(registration_result[0], User)
    assert publish_result == ["published"]
    acceptance = UserLegalAcceptance.objects.get(user__login="race_register_user")
    assert acceptance.terms_version == "race-v1"
    assert acceptance.privacy_version == "race-p1"
    assert LegalDocumentVersion.objects.get(pk=draft.pk).status == "published"
