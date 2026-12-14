from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connections
from django.test import override_settings
from tests.integration.legal_helpers import active_language_list, draft_version, publish_version

from apps.accounts.models import User
from apps.content.models import LegalDocumentVersion
from apps.content.services.legal import (
    LegalConfigurationError,
    LegalValidationError,
    create_legal_draft,
    missing_translation_languages,
    publish_legal_version,
    resolve_registration_versions,
    save_legal_translation,
    validate_version_label,
)
from apps.i18n.models import Language


@pytest.mark.parametrize("value", ["v1", "2026-12-01", "Release_1", "1.2.3"])
def test_valid_version_labels_are_preserved(value: str) -> None:
    assert validate_version_label(value) == value


@pytest.mark.parametrize("value", ["", "draft", "DRAFT", "has space", "x" * 33, "-bad"])
def test_invalid_version_labels_are_rejected(value: str) -> None:
    with pytest.raises(LegalValidationError):
        validate_version_label(value)


@pytest.mark.django_db
def test_create_draft_rejects_duplicate_version() -> None:
    document, _version = draft_version("terms", "dupe-v1")
    with pytest.raises(LegalValidationError) as exc:
        create_legal_draft(document, version="dupe-v1")
    assert exc.value.code == "duplicate_version"


@pytest.mark.django_db
def test_translation_is_sanitized_and_locked_after_publication() -> None:
    _document, version = draft_version("privacy", "sanitize-v1", languages=[])
    language = Language.objects.get(code="en")
    saved = save_legal_translation(
        version,
        language=language,
        title="Privacy",
        body='<p onclick="evil()">hello</p><script>alert(1)</script>',
    )
    assert "<script" not in saved.body
    assert "onclick" not in saved.body

    version.status = LegalDocumentVersion.STATUS_PUBLISHED
    version.published_at = version.created_at
    version.save(update_fields=["status", "published_at", "updated_at"])

    with pytest.raises(LegalValidationError):
        save_legal_translation(version, language=language, title="x", body="<p>x</p>")


@pytest.mark.django_db
def test_publish_requires_every_active_language() -> None:
    en = Language.objects.get(code="en")
    _document, version = draft_version("terms", "coverage-v1", languages=[en])

    with pytest.raises(LegalValidationError) as exc:
        publish_legal_version(version)
    assert exc.value.code == "translation_coverage"
    version.refresh_from_db()
    assert version.status == LegalDocumentVersion.STATUS_DRAFT
    assert missing_translation_languages(version)


@pytest.mark.django_db
def test_publish_archives_previous_and_records_publisher() -> None:
    actor = User.objects.create_user(login="legal_owner", password="correct horse battery staple")
    _document, previous = publish_version("terms", "archive-v1")
    _document, draft = draft_version("terms", "archive-v2")

    result = publish_legal_version(draft, actor=actor)

    assert result.archived_version == "archive-v1"
    previous.refresh_from_db()
    draft.refresh_from_db()
    assert previous.status == LegalDocumentVersion.STATUS_ARCHIVED
    assert draft.status == LegalDocumentVersion.STATUS_PUBLISHED
    assert draft.published_by_id == actor.id


@pytest.mark.django_db
def test_publish_rejects_non_draft() -> None:
    _document, published = publish_version("terms", "already-v1")
    with pytest.raises(LegalValidationError) as exc:
        publish_legal_version(published)
    assert exc.value.code == "version_not_draft"


@pytest.mark.django_db
@override_settings(TERMS_VERSION="v1", PRIVACY_VERSION="p1")
def test_registration_versions_require_exact_published_match() -> None:
    publish_version("terms", "v1")
    publish_version("privacy", "p1")

    resolved = resolve_registration_versions()
    assert resolved.terms_version == "v1"
    assert resolved.privacy_version == "p1"


@pytest.mark.django_db
@override_settings(TERMS_VERSION="v2", PRIVACY_VERSION="p1")
def test_registration_versions_fail_closed_on_mismatch() -> None:
    publish_version("terms", "v1")
    publish_version("privacy", "p1")

    with pytest.raises(LegalConfigurationError) as exc:
        resolve_registration_versions()
    assert exc.value.reason in {"version_mismatch", "not_published"}


@pytest.mark.django_db
@override_settings(TERMS_VERSION="draft", PRIVACY_VERSION="p1")
def test_registration_versions_fail_closed_on_draft_setting() -> None:
    publish_version("terms", "v1")
    publish_version("privacy", "p1")

    with pytest.raises(LegalConfigurationError) as exc:
        resolve_registration_versions()
    assert exc.value.reason == "draft_setting"


@pytest.mark.django_db(transaction=True)
def test_concurrent_publishes_leave_exactly_one_published_version() -> None:
    _document, first = draft_version("terms", "race-v1")
    _document, second = draft_version("terms", "race-v2")
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker(version_id) -> None:
        try:
            barrier.wait(timeout=10)
            publish_legal_version(LegalDocumentVersion.objects.get(pk=version_id))
            results.append("ok")
        except Exception as exc:  # pragma: no cover - reported as a test failure
            results.append(repr(exc))
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(worker, [first.pk, second.pk]))

    assert results == ["ok", "ok"]
    statuses = list(
        LegalDocumentVersion.objects.filter(pk__in=[first.pk, second.pk]).values_list(
            "status", flat=True
        )
    )
    assert statuses.count(LegalDocumentVersion.STATUS_PUBLISHED) == 1
    assert statuses.count(LegalDocumentVersion.STATUS_ARCHIVED) == 1


@pytest.mark.django_db
def test_active_language_list_is_not_empty() -> None:
    assert active_language_list()


@pytest.mark.django_db
@pytest.mark.parametrize("body", ["<p><br></p>", "<p>&nbsp;</p>", "<script>hidden()</script>"])
def test_blank_markup_cannot_be_published(body: str) -> None:
    _, draft = draft_version("terms", "empty-text", body=body)
    with pytest.raises(LegalValidationError) as exc:
        publish_legal_version(draft)
    assert exc.value.code == "translation_coverage"
