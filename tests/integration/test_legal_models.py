from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.utils import timezone
from tests.integration.legal_helpers import draft_version, publish_version

from apps.content.models import (
    LegalDocument,
    LegalDocumentVersion,
    LegalDocumentVersionTranslation,
)
from apps.i18n.models import Language


@pytest.mark.django_db
def test_published_version_is_immutable_at_model_and_database_levels() -> None:
    _document, version = publish_version("terms", "immutable-v1", effective_date=date(2026, 12, 1))
    translation = version.translations.get(language__code="en")

    version.version = "immutable-v2"
    with pytest.raises(ValidationError):
        version.save(update_fields=["version", "updated_at"])
    version.refresh_from_db()

    translation.body = "<p>changed</p>"
    with pytest.raises(ValidationError):
        translation.save(update_fields=["body", "updated_at"])

    with pytest.raises(ValidationError):
        translation.delete()
    with pytest.raises(ValidationError):
        version.delete()

    with pytest.raises(DatabaseError), transaction.atomic():
        LegalDocumentVersionTranslation.objects.filter(pk=translation.pk).update(
            body="<p>raw update</p>"
        )
    with pytest.raises(DatabaseError), transaction.atomic():
        LegalDocumentVersion.objects.filter(pk=version.pk).update(version="raw-v2")
    with pytest.raises(DatabaseError), transaction.atomic():
        LegalDocumentVersionTranslation.objects.filter(pk=translation.pk).delete()


@pytest.mark.django_db
def test_draft_is_editable_and_new_publication_archives_previous() -> None:
    _document, draft = draft_version("terms", "draft-v1")
    translation = draft.translations.get(language__code="en")
    translation.body = "<p>draft edit</p>"
    translation.save(update_fields=["body", "updated_at"])
    translation.refresh_from_db()
    assert translation.body == "<p>draft edit</p>"

    _document, published = publish_version("terms", "published-v1")
    new_draft = LegalDocumentVersion.objects.create(
        document=published.document,
        version="published-v2",
        status=LegalDocumentVersion.STATUS_DRAFT,
    )
    for language in Language.objects.filter(is_active=True):
        LegalDocumentVersionTranslation.objects.create(
            version=new_draft,
            language=language,
            title=f"V2 {language.code}",
            body="<p>v2</p>",
        )

    from apps.content.services.legal import publish_legal_version

    result = publish_legal_version(new_draft)
    assert result.version.status == LegalDocumentVersion.STATUS_PUBLISHED
    published.refresh_from_db()
    assert published.status == LegalDocumentVersion.STATUS_ARCHIVED
    assert result.archived_version == "published-v1"
    assert (
        LegalDocumentVersion.objects.filter(
            document=published.document,
            status=LegalDocumentVersion.STATUS_PUBLISHED,
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_database_allows_only_one_published_version_per_document() -> None:
    document, _ = LegalDocument.objects.get_or_create(code="terms", defaults={"is_active": True})
    first = LegalDocumentVersion.objects.create(
        document=document,
        version="v1",
        status=LegalDocumentVersion.STATUS_DRAFT,
    )
    second = LegalDocumentVersion.objects.create(
        document=document,
        version="v2",
        status=LegalDocumentVersion.STATUS_DRAFT,
    )
    first.status = LegalDocumentVersion.STATUS_PUBLISHED
    first.published_at = timezone.now()
    first.save(update_fields=["status", "published_at", "updated_at"])

    second.status = LegalDocumentVersion.STATUS_PUBLISHED
    second.published_at = timezone.now()
    with pytest.raises(IntegrityError), transaction.atomic():
        second.save(update_fields=["status", "published_at", "updated_at"])


@pytest.mark.django_db
def test_publication_check_constraint_rejects_published_without_timestamp() -> None:
    document, _ = LegalDocument.objects.get_or_create(code="privacy", defaults={"is_active": True})
    with pytest.raises(IntegrityError), transaction.atomic():
        LegalDocumentVersion.objects.create(
            document=document,
            version="bad",
            status=LegalDocumentVersion.STATUS_PUBLISHED,
        )


@pytest.mark.django_db
def test_deleting_a_draft_version_removes_its_translations() -> None:
    _document, draft = draft_version("terms", "cascade-v1")
    assert draft.translations.exists()

    draft.delete()

    assert not LegalDocumentVersion.objects.filter(pk=draft.pk).exists()
    assert not LegalDocumentVersionTranslation.objects.filter(version_id=draft.pk).exists()


@pytest.mark.django_db
def test_version_label_constraint_rejects_draft_and_invalid_labels() -> None:
    document, _ = LegalDocument.objects.get_or_create(code="privacy", defaults={"is_active": True})
    with pytest.raises(IntegrityError), transaction.atomic():
        LegalDocumentVersion.objects.create(document=document, version="draft")
    with pytest.raises(IntegrityError), transaction.atomic():
        LegalDocumentVersion.objects.create(document=document, version="has space")
