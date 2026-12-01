"""Domain services for versioned legal documents (§2.21).

Public reads only ever resolve a published version. CRM writes are limited to
the ``CONTENT_MANAGE`` capability and publish is a separate owner-only action.
Published versions and their translations are immutable; the model and
PostgreSQL trigger provide the same guarantee for direct ORM/SQL access.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.content.models import (
    LegalDocument,
    LegalDocumentVersion,
    LegalDocumentVersionTranslation,
)
from apps.content.services.sanitize import sanitize_html
from apps.i18n.models import Language

logger = logging.getLogger(__name__)

LEGAL_CODES = (LegalDocument.CODE_TERMS, LegalDocument.CODE_PRIVACY)
MAX_BODY_LENGTH = 100_000
MAX_TITLE_LENGTH = 200
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
LEGAL_GATE_MESSAGE = "Регистрация временно недоступна: юридические документы не опубликованы."


class LegalValidationError(ValueError):
    """A safe validation failure for the CRM/public legal workflow."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class LegalConfigurationError(ValidationError):
    """A fail-closed registration gate failure; details stay in logs."""

    def __init__(self, reason: str, message: str = LEGAL_GATE_MESSAGE) -> None:
        super().__init__(message)
        self.reason = reason
        self.safe_message = message

    def __str__(self) -> str:
        return self.safe_message


@dataclass(frozen=True, slots=True)
class RegistrationLegalVersions:
    terms: LegalDocumentVersion
    privacy: LegalDocumentVersion

    @property
    def terms_version(self) -> str:
        return self.terms.version

    @property
    def privacy_version(self) -> str:
        return self.privacy.version


@dataclass(frozen=True, slots=True)
class LegalPublishResult:
    version: LegalDocumentVersion
    archived_version: str = ""


def active_languages() -> list[Language]:
    return list(Language.objects.filter(is_active=True).order_by("sort_order", "code"))


def get_legal_document(code: str) -> LegalDocument | None:
    """Return an active document by code; inactive documents are unavailable."""
    return LegalDocument.objects.filter(code=str(code).strip().lower(), is_active=True).first()


def get_published_legal_version(code: str) -> LegalDocumentVersion | None:
    """Return the single currently published version for a document, if any."""
    return (
        LegalDocumentVersion.objects.filter(
            document__code=str(code).strip().lower(),
            document__is_active=True,
            status=LegalDocumentVersion.STATUS_PUBLISHED,
        )
        .select_related("document")
        .prefetch_related("translations__language")
        .first()
    )


def configured_version(code: str) -> str:
    if code == LegalDocument.CODE_TERMS:
        return str(settings.TERMS_VERSION or "").strip()
    if code == LegalDocument.CODE_PRIVACY:
        return str(settings.PRIVACY_VERSION or "").strip()
    raise LegalValidationError("unknown_document", "Неизвестный юридический документ.")


def validate_version_label(raw: str) -> str:
    value = str(raw or "").strip()
    if not value:
        raise LegalValidationError("version_required", "Укажите версию документа.")
    if value.lower() == "draft":
        raise LegalValidationError("version_reserved", "Версия «draft» зарезервирована.")
    if not _VERSION_RE.fullmatch(value):
        raise LegalValidationError(
            "invalid_version",
            "Версия: 1–32 символа, латинские буквы, цифры, точка, дефис или подчёркивание.",
        )
    return value


def _published_translations(version: LegalDocumentVersion) -> list[LegalDocumentVersionTranslation]:
    return list(version.translations.select_related("language").all())


def missing_translation_languages(version: LegalDocumentVersion) -> list[str]:
    """Return active language codes without a non-empty translation."""
    translations = {
        str(translation.language.code).lower(): translation
        for translation in _published_translations(version)
    }
    missing: list[str] = []
    for language in active_languages():
        translation = translations.get(str(language.code).lower())
        if translation is None or not translation.title.strip() or not translation.body.strip():
            missing.append(str(language.code).lower())
    return missing


def _has_usable_translation(version: LegalDocumentVersion) -> bool:
    return any(
        translation.title.strip() and translation.body.strip()
        for translation in _published_translations(version)
    )


def _registration_documents(*, for_update: bool) -> dict[str, LegalDocument]:
    """Load both documents, optionally locking each row in a fixed code order.

    Registration and publication both serialize on ``LegalDocument`` rows. The
    code order (``privacy`` then ``terms``) is stable and compatible with
    ``publish_legal_version``, which locks one document and then its version.
    Explicit per-row locks keep the acquisition order independent of the query
    plan.
    """
    documents: dict[str, LegalDocument] = {}
    if for_update:
        for code in sorted(LEGAL_CODES):
            document = LegalDocument.objects.select_for_update().filter(code=code).first()
            if document is not None:
                documents[str(document.code).lower()] = document
        return documents
    for document in LegalDocument.objects.filter(code__in=LEGAL_CODES):
        documents[str(document.code).lower()] = document
    return documents


def resolve_registration_versions(*, for_update: bool = False) -> RegistrationLegalVersions:
    """Resolve the exact published versions pinned by settings.

    Any missing document, missing published version, ``draft`` setting,
    version mismatch or empty published text fails closed. No write happens
    here, so a failure cannot create a user or acceptance row.

    ``for_update=True`` is for the registration transaction: it locks both
    document rows before reading their published versions, so a concurrent
    publication cannot slip between validation and the acceptance write.
    """
    documents = _registration_documents(for_update=for_update)
    try:
        terms = _resolve_one(LegalDocument.CODE_TERMS, documents.get(LegalDocument.CODE_TERMS))
        privacy = _resolve_one(
            LegalDocument.CODE_PRIVACY,
            documents.get(LegalDocument.CODE_PRIVACY),
        )
    except LegalConfigurationError as exc:
        logger.warning("accounts.registration.legal_unavailable", extra={"reason": exc.reason})
        raise
    return RegistrationLegalVersions(terms=terms, privacy=privacy)


def _resolve_one(code: str, document: LegalDocument | None) -> LegalDocumentVersion:
    expected = configured_version(code)
    if not expected or expected.lower() == "draft":
        raise LegalConfigurationError("draft_setting")

    if document is None or not document.is_active:
        raise LegalConfigurationError("missing_document")

    published = (
        document.versions.filter(status=LegalDocumentVersion.STATUS_PUBLISHED)
        .prefetch_related("translations__language")
        .first()
    )
    if published is None:
        raise LegalConfigurationError("not_published")
    if published.version != expected:
        raise LegalConfigurationError("version_mismatch")
    if not _has_usable_translation(published):
        raise LegalConfigurationError("empty_translation")
    return published


@transaction.atomic
def create_legal_draft(
    document: LegalDocument,
    *,
    version: str,
    effective_date: date | None = None,
    actor: Any = None,
) -> LegalDocumentVersion:
    if document.code not in LEGAL_CODES:
        raise LegalValidationError("unknown_document", "Неизвестный юридический документ.")
    clean_version = validate_version_label(version)
    if document.versions.filter(version=clean_version).exists():
        raise LegalValidationError("duplicate_version", "Такая версия уже существует.")
    return LegalDocumentVersion.objects.create(
        document=document,
        version=clean_version,
        effective_date=effective_date,
        created_by=actor if getattr(actor, "pk", None) else None,
    )


@transaction.atomic
def save_legal_translation(
    version: LegalDocumentVersion,
    *,
    language: Language,
    title: str,
    body: str,
) -> LegalDocumentVersionTranslation:
    """Save a draft translation; sanitization and limits are applied here.

    The version row is locked so a concurrent owner publication cannot move
    the version to ``published`` between the status check and the translation
    write. The DB trigger also takes a key-share lock on the parent row.
    """
    version = LegalDocumentVersion.objects.select_for_update().get(pk=version.pk)
    if version.status != LegalDocumentVersion.STATUS_DRAFT:
        raise LegalValidationError(
            "version_published",
            "Опубликованную версию нельзя изменять. Создайте новую версию.",
        )
    if not language.is_active:
        raise LegalValidationError("inactive_language", "Язык не активен.")

    clean_title = str(title or "").strip()
    if len(clean_title) > MAX_TITLE_LENGTH:
        raise LegalValidationError(
            "title_too_long",
            f"Заголовок длиннее {MAX_TITLE_LENGTH} символов.",
        )
    if "\x00" in clean_title:
        raise LegalValidationError("title_control", "Недопустимые управляющие символы.")

    clean_body = sanitize_html(str(body or ""))
    if len(clean_body) > MAX_BODY_LENGTH:
        raise LegalValidationError("body_too_long", "Тело документа слишком длинное.")
    if "\x00" in clean_body:
        raise LegalValidationError("body_control", "Недопустимые управляющие символы.")

    translation, _ = LegalDocumentVersionTranslation.objects.update_or_create(
        version=version,
        language=language,
        defaults={"title": clean_title, "body": clean_body},
    )
    return translation


@transaction.atomic
def publish_legal_version(
    version: LegalDocumentVersion,
    *,
    actor: Any = None,
) -> LegalPublishResult:
    """Atomically publish a draft and archive the previous published version.

    The document row is locked so concurrent publishes serialize. Every active
    language must have a non-empty translation; missing languages fail closed.
    """
    document = LegalDocument.objects.select_for_update().get(pk=version.document_id)
    locked = (
        LegalDocumentVersion.objects.select_for_update()
        .select_related("document")
        .get(pk=version.pk)
    )
    if locked.document_id != document.pk:
        raise LegalValidationError("version_document", "Версия не принадлежит документу.")
    if not document.is_active:
        raise LegalValidationError("document_inactive", "Документ отключён.")
    if locked.status != LegalDocumentVersion.STATUS_DRAFT:
        raise LegalValidationError(
            "version_not_draft",
            "Опубликовать можно только черновик версии.",
        )

    validate_version_label(locked.version)
    if not active_languages():
        raise LegalValidationError(
            "no_active_languages",
            "Не настроен ни один активный язык.",
        )
    missing = missing_translation_languages(locked)
    if missing:
        raise LegalValidationError(
            "translation_coverage",
            "Добавьте непустые переводы для языков: " + ", ".join(missing) + ".",
        )

    now = timezone.now()
    previous = (
        LegalDocumentVersion.objects.filter(
            document=document,
            status=LegalDocumentVersion.STATUS_PUBLISHED,
        )
        .exclude(pk=locked.pk)
        .order_by("-published_at", "-created_at")
        .first()
    )
    archived_version = previous.version if previous is not None else ""

    # Archive first: the partial unique index permits only one published row
    # per document. The trigger explicitly allows published -> archived.
    LegalDocumentVersion.objects.filter(
        document=document,
        status=LegalDocumentVersion.STATUS_PUBLISHED,
    ).exclude(pk=locked.pk).update(status=LegalDocumentVersion.STATUS_ARCHIVED, updated_at=now)

    locked.status = LegalDocumentVersion.STATUS_PUBLISHED
    locked.published_at = now
    locked.published_by = actor if getattr(actor, "pk", None) else None
    locked.save(update_fields=["status", "published_at", "published_by", "updated_at"])

    return LegalPublishResult(version=locked, archived_version=archived_version)


__all__ = [
    "LEGAL_CODES",
    "LEGAL_GATE_MESSAGE",
    "MAX_BODY_LENGTH",
    "LegalConfigurationError",
    "LegalPublishResult",
    "LegalValidationError",
    "RegistrationLegalVersions",
    "active_languages",
    "configured_version",
    "create_legal_draft",
    "get_legal_document",
    "get_published_legal_version",
    "missing_translation_languages",
    "publish_legal_version",
    "resolve_registration_versions",
    "save_legal_translation",
    "validate_version_label",
]
