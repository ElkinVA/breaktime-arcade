"""Small fixtures for the legal-document integration tests."""

from __future__ import annotations

from datetime import date

from django.utils import timezone

from apps.content.models import (
    LegalDocument,
    LegalDocumentVersion,
    LegalDocumentVersionTranslation,
)
from apps.i18n.models import Language

DEFAULT_BODY = "<p>Test-only legal text for automated tests.</p>"


def active_language_list() -> list[Language]:
    return list(Language.objects.filter(is_active=True).order_by("sort_order", "code"))


def publish_version(
    code: str,
    label: str,
    *,
    body: str = DEFAULT_BODY,
    effective_date: date | None = None,
    languages: list[Language] | None = None,
) -> tuple[LegalDocument, LegalDocumentVersion]:
    """Create and directly publish a version, bypassing the CRM audit path."""
    document, _ = LegalDocument.objects.get_or_create(
        code=code,
        defaults={"is_active": True},
    )
    version = LegalDocumentVersion.objects.create(
        document=document,
        version=label,
        effective_date=effective_date,
        status=LegalDocumentVersion.STATUS_DRAFT,
    )
    for language in languages or active_language_list():
        LegalDocumentVersionTranslation.objects.create(
            version=version,
            language=language,
            title=f"Test {code} ({language.code})",
            body=body,
        )
    version.status = LegalDocumentVersion.STATUS_PUBLISHED
    version.published_at = timezone.now()
    version.save(update_fields=["status", "published_at", "updated_at"])
    return document, version


def draft_version(
    code: str,
    label: str,
    *,
    body: str = DEFAULT_BODY,
    languages: list[Language] | None = None,
) -> tuple[LegalDocument, LegalDocumentVersion]:
    document, _ = LegalDocument.objects.get_or_create(
        code=code,
        defaults={"is_active": True},
    )
    version = LegalDocumentVersion.objects.create(
        document=document,
        version=label,
        status=LegalDocumentVersion.STATUS_DRAFT,
    )
    for language in languages or active_language_list():
        LegalDocumentVersionTranslation.objects.create(
            version=version,
            language=language,
            title=f"Test {code} ({language.code})",
            body=body,
        )
    return document, version
