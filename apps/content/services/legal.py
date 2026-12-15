"""Domain services for versioned legal documents (§2.21).

Public reads only ever resolve a published version. CRM writes are limited to
the ``CONTENT_MANAGE`` capability and publish is a separate owner-only action.
Published versions and their translations are immutable; the model and
PostgreSQL trigger provide the same guarantee for direct ORM/SQL access.
"""

from __future__ import annotations

import logging
import re
import secrets
from dataclasses import dataclass
from datetime import date
from html import unescape
from typing import Any

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.html import strip_tags

from apps.content.models import (
    LegalDocument,
    LegalDocumentVersion,
    LegalDocumentVersionTranslation,
)
from apps.content.services.sanitize import sanitize_html
from apps.core.legal import is_draft_version, ready_language_codes
from apps.i18n.models import Language

logger = logging.getLogger(__name__)

LEGAL_CODES = (LegalDocument.CODE_TERMS, LegalDocument.CODE_PRIVACY)
MAX_BODY_LENGTH = 100_000
MAX_TITLE_LENGTH = 200
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
LEGAL_GATE_MESSAGE = "Регистрация временно недоступна: юридические документы не опубликованы."
REGISTRATION_SNAPSHOT_SALT = "ba.registration.legal-snapshot:v1"
REGISTRATION_SNAPSHOT_FORMAT_VERSION = 1
_REGISTRATION_SNAPSHOT_KEYS = frozenset({"v", "nonce", "terms", "privacy"})
_REGISTRATION_SNAPSHOT_VERSION_KEYS = frozenset({"code", "document_id", "version_id", "label"})
_REGISTRATION_SNAPSHOT_DEFAULT_MAX_AGE = 3600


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


class InvalidRegistrationSnapshot(Exception):
    """A signed registration snapshot failed signature, expiry or structure."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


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
class SnapshotVersion:
    code: str
    document_id: str
    version_id: str
    label: str


@dataclass(frozen=True, slots=True)
class RegistrationLegalSnapshot:
    format_version: int
    nonce: str
    terms: SnapshotVersion
    privacy: SnapshotVersion

    def matches(self, live: RegistrationLegalVersions) -> bool:
        return (
            self.terms.code == LegalDocument.CODE_TERMS
            and self.privacy.code == LegalDocument.CODE_PRIVACY
            and self.terms.document_id == str(live.terms.document_id)
            and self.terms.version_id == str(live.terms.pk)
            and self.terms.label == live.terms.version
            and self.privacy.document_id == str(live.privacy.document_id)
            and self.privacy.version_id == str(live.privacy.pk)
            and self.privacy.label == live.privacy.version
        )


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
    if is_draft_version(value):
        raise LegalValidationError("version_reserved", "Это обозначение версии зарезервировано.")
    if not _VERSION_RE.fullmatch(value):
        raise LegalValidationError(
            "invalid_version",
            "Версия: 1–32 символа, латинские буквы, цифры, точка, дефис или подчёркивание.",
        )
    return value


def _published_translations(version: LegalDocumentVersion) -> list[LegalDocumentVersionTranslation]:
    return list(version.translations.select_related("language").all())


def translation_complete(row: LegalDocumentVersionTranslation) -> bool:
    """Formatting tags and non-breaking spaces cannot constitute consent text."""
    return bool(row.title.strip() and unescape(strip_tags(sanitize_html(row.body))).strip())


def missing_translation_languages(version: LegalDocumentVersion) -> list[str]:
    """Return active language codes without a non-empty translation."""
    translations = {
        str(translation.language.code).lower(): translation
        for translation in _published_translations(version)
    }
    missing: list[str] = []
    for language in active_languages():
        translation = translations.get(str(language.code).lower())
        if translation is None or not translation_complete(translation):
            missing.append(str(language.code).lower())
    return missing


def approved_translations(
    code: str, languages: tuple[str, ...]
) -> dict[str, LegalDocumentVersionTranslation]:
    """Resolve the page and its alternates from the same published version."""
    label = configured_version(code)
    if is_draft_version(label) or not _VERSION_RE.fullmatch(label):
        return {}
    rows = LegalDocumentVersionTranslation.objects.filter(
        version__document__code=code,
        version__document__is_active=True,
        version__status=LegalDocumentVersion.STATUS_PUBLISHED,
        version__version=label,
        language__code__in=languages,
        language__is_active=True,
    ).select_related("language")
    return {row.language.code.lower(): row for row in rows if translation_complete(row)}


def approved_translation(code: str, language: str) -> LegalDocumentVersionTranslation | None:
    return approved_translations(code, (language,)).get(language.lower())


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
    if is_draft_version(expected) or not _VERSION_RE.fullmatch(expected):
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
    available = {
        row.language.code
        for row in published.translations.all()
        if row.language.is_active and translation_complete(row)
    }
    if not available.issuperset(ready_language_codes()):
        raise LegalConfigurationError("empty_translation")
    return published


def _snapshot_max_age() -> int:
    value = getattr(
        settings,
        "REGISTRATION_LEGAL_SNAPSHOT_MAX_AGE_SECONDS",
        _REGISTRATION_SNAPSHOT_DEFAULT_MAX_AGE,
    )
    try:
        return max(0, int(value))
    except TypeError, ValueError:
        return _REGISTRATION_SNAPSHOT_DEFAULT_MAX_AGE


def issue_registration_snapshot(versions: RegistrationLegalVersions | None = None) -> str:
    """Sign the exact published legal versions rendered by the registration form."""
    versions = versions or resolve_registration_versions()
    payload = {
        "v": REGISTRATION_SNAPSHOT_FORMAT_VERSION,
        "nonce": secrets.token_urlsafe(16),
        "terms": {
            "code": LegalDocument.CODE_TERMS,
            "document_id": str(versions.terms.document_id),
            "version_id": str(versions.terms.pk),
            "label": versions.terms.version,
        },
        "privacy": {
            "code": LegalDocument.CODE_PRIVACY,
            "document_id": str(versions.privacy.document_id),
            "version_id": str(versions.privacy.pk),
            "label": versions.privacy.version,
        },
    }
    return signing.dumps(payload, salt=REGISTRATION_SNAPSHOT_SALT, compress=True)


def _snapshot_entry(code: str, value: Any) -> SnapshotVersion:
    if not isinstance(value, dict) or set(value) != _REGISTRATION_SNAPSHOT_VERSION_KEYS:
        raise InvalidRegistrationSnapshot("structure")
    if value.get("code") != code:
        raise InvalidRegistrationSnapshot("structure")
    document_id = value.get("document_id")
    version_id = value.get("version_id")
    label = value.get("label")
    if (
        not isinstance(document_id, str)
        or not 8 <= len(document_id) <= 64
        or not isinstance(version_id, str)
        or not 8 <= len(version_id) <= 64
        or not isinstance(label, str)
        or not 1 <= len(label) <= 32
    ):
        raise InvalidRegistrationSnapshot("structure")
    return SnapshotVersion(
        code=code,
        document_id=document_id,
        version_id=version_id,
        label=label,
    )


def _snapshot_from_payload(payload: Any) -> RegistrationLegalSnapshot:
    if not isinstance(payload, dict) or set(payload) != _REGISTRATION_SNAPSHOT_KEYS:
        raise InvalidRegistrationSnapshot("structure")
    if (
        type(payload.get("v")) is not int
        or payload.get("v") != REGISTRATION_SNAPSHOT_FORMAT_VERSION
    ):
        raise InvalidRegistrationSnapshot("structure")
    nonce = payload.get("nonce")
    if not isinstance(nonce, str) or not 1 <= len(nonce) <= 64:
        raise InvalidRegistrationSnapshot("structure")
    return RegistrationLegalSnapshot(
        format_version=payload["v"],
        nonce=nonce,
        terms=_snapshot_entry(LegalDocument.CODE_TERMS, payload.get("terms")),
        privacy=_snapshot_entry(LegalDocument.CODE_PRIVACY, payload.get("privacy")),
    )


def verify_registration_snapshot(token: str) -> RegistrationLegalSnapshot:
    """Verify a signed registration snapshot and return its structured payload."""
    raw = str(token or "").strip()
    if not raw:
        raise InvalidRegistrationSnapshot("missing")
    try:
        payload = signing.loads(
            raw,
            salt=REGISTRATION_SNAPSHOT_SALT,
            max_age=_snapshot_max_age(),
        )
    except signing.SignatureExpired as exc:
        raise InvalidRegistrationSnapshot("expired") from exc
    except signing.BadSignature as exc:
        raise InvalidRegistrationSnapshot("signature") from exc
    except (ValueError, TypeError, KeyError) as exc:
        raise InvalidRegistrationSnapshot("structure") from exc
    return _snapshot_from_payload(payload)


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
    "REGISTRATION_SNAPSHOT_FORMAT_VERSION",
    "REGISTRATION_SNAPSHOT_SALT",
    "InvalidRegistrationSnapshot",
    "LegalConfigurationError",
    "LegalPublishResult",
    "LegalValidationError",
    "RegistrationLegalSnapshot",
    "RegistrationLegalVersions",
    "SnapshotVersion",
    "active_languages",
    "configured_version",
    "create_legal_draft",
    "get_legal_document",
    "get_published_legal_version",
    "issue_registration_snapshot",
    "missing_translation_languages",
    "publish_legal_version",
    "resolve_registration_versions",
    "save_legal_translation",
    "validate_version_label",
    "verify_registration_snapshot",
]
