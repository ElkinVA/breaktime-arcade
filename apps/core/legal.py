"""Legal document registry and fail-closed version policy.

The portal publishes two legal documents: combined Terms & Game Rules and a
Privacy Notice that includes the cookies section. Texts are draft templates
until the owner/legal reviewer supplies the missing controller, contact,
jurisdiction, effective-date and provider values.

The displayed document version and the version persisted in
``UserLegalAcceptance`` come from the same settings values. Production refuses
to start unless both values are approved (non-draft) labels.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template import TemplateDoesNotExist
from django.template.loader import get_template
from django.utils.translation import get_language

FALLBACK_LANGUAGE_CODE = "en"
DRAFT_VERSION_MARKERS = frozenset({"", "draft", "unapproved", "pending", "tbd", "todo"})
MAX_VERSION_LENGTH = 32
# Same conservative label shape as the release preflight. Angle brackets,
# whitespace, brackets and other placeholder forms must never pass production.
VERSION_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
_SAFE_LANGUAGE = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})?$")


@dataclass(frozen=True)
class LegalDocument:
    """One public legal document served under ``/<lang>/legal/<slug>/``."""

    slug: str
    title: str
    description: str
    version_setting: str


LEGAL_DOCUMENTS: dict[str, LegalDocument] = {
    "terms": LegalDocument(
        slug="terms",
        title="Terms & Game Rules",
        description=("Draft terms for using the Breaktime Arcade portal, accounts and games."),
        version_setting="TERMS_VERSION",
    ),
    "privacy": LegalDocument(
        slug="privacy",
        title="Privacy Notice",
        description=(
            "Draft privacy notice describing account, gameplay, security and cookie data."
        ),
        version_setting="PRIVACY_VERSION",
    ),
}


def get_document(slug: str) -> LegalDocument | None:
    return LEGAL_DOCUMENTS.get(slug)


def _body_template_name(document: LegalDocument, language_code: str) -> str:
    return f"legal/{document.slug}_{language_code}.html"


def _template_exists(document: LegalDocument, language_code: str) -> bool:
    try:
        get_template(_body_template_name(document, language_code))
    except TemplateDoesNotExist:
        return False
    return True


def _configured_language_codes() -> tuple[str, ...]:
    raw = getattr(settings, "LEGAL_READY_LANGUAGES", (FALLBACK_LANGUAGE_CODE,))
    if isinstance(raw, str):
        values: tuple[object, ...] = (raw,)
    else:
        values = tuple(raw)
    codes: list[str] = []
    for value in values:
        code = str(value).strip().lower()
        if code and _SAFE_LANGUAGE.fullmatch(code) and code not in codes:
            codes.append(code)
    if FALLBACK_LANGUAGE_CODE not in codes:
        codes.insert(0, FALLBACK_LANGUAGE_CODE)
    return tuple(codes)


def uses_legal_crm() -> bool:
    """Production always requires the owner's published documents."""
    return bool(settings.LEGAL_ENFORCE_APPROVED_VERSIONS or settings.LEGAL_CRM_ENABLED)


def ready_language_codes() -> tuple[str, ...]:
    """Languages with complete legal templates and an active portal locale.

    A language is advertised only when both legal bodies exist. This prevents
    an incomplete translation from being presented as ready through canonical
    or hreflang metadata. If the language registry is temporarily unavailable
    the configured list is used; the legal templates themselves are static.
    """
    # Import lazily: this module is also imported from config/celery.py before
    # Django's app registry is ready. The i18n service package imports models.
    from apps.i18n.services.language_registry import get_active_language_codes_safely

    configured = _configured_language_codes()
    active = set(get_active_language_codes_safely())
    if uses_legal_crm():
        return tuple(code for code in configured if code in active) or (FALLBACK_LANGUAGE_CODE,)
    ready = tuple(
        code
        for code in configured
        if (not active or code in active)
        and all(_template_exists(document, code) for document in LEGAL_DOCUMENTS.values())
    )
    if ready:
        return ready
    return (FALLBACK_LANGUAGE_CODE,)


def fallback_language_code() -> str:
    ready = ready_language_codes()
    return FALLBACK_LANGUAGE_CODE if FALLBACK_LANGUAGE_CODE in ready else ready[0]


def legal_path(document_slug: str, language_code: str | None = None) -> str:
    """Return a safe locale-aware path for a legal document.

    The requested language is used only when it is legally ready; otherwise
    the visitor is sent to the fallback locale. Callers never construct legal
    URLs from raw user input.
    """
    document = LEGAL_DOCUMENTS[document_slug]
    ready = ready_language_codes()
    requested = str(language_code or get_language() or FALLBACK_LANGUAGE_CODE).lower()
    selected = requested if requested in ready else fallback_language_code()
    return f"/{selected}/legal/{document.slug}/"


def legal_body_template(document: LegalDocument, language_code: str) -> str:
    """Body template for a ready language, falling back to English."""
    if language_code in ready_language_codes() and _template_exists(document, language_code):
        return _body_template_name(document, language_code)
    return _body_template_name(document, FALLBACK_LANGUAGE_CODE)


def legal_version(document: LegalDocument) -> str:
    return str(getattr(settings, document.version_setting, "draft")).strip()


def is_draft_version(version: str) -> bool:
    return version.strip().lower() in DRAFT_VERSION_MARKERS


def is_document_draft(document: LegalDocument) -> bool:
    version = legal_version(document)
    # A placeholder/invalid label must never be presented as a published
    # document, even in a dev/staging preview where enforcement is disabled.
    return is_draft_version(version) or not VERSION_LABEL.fullmatch(version)


def legal_configuration_errors() -> list[str]:
    """Return production-blocking version problems; empty when enforcement is off."""
    if not getattr(settings, "LEGAL_ENFORCE_APPROVED_VERSIONS", False):
        return []
    errors: list[str] = []
    for document in LEGAL_DOCUMENTS.values():
        version = legal_version(document)
        if is_draft_version(version):
            errors.append(
                f"{document.version_setting} must be an approved published version in "
                f"production (got {version!r})."
            )
        elif not VERSION_LABEL.fullmatch(version):
            errors.append(
                f"{document.version_setting} has an invalid production label; use "
                f"1-{MAX_VERSION_LENGTH} ASCII letters, digits, '.', '_' or '-' and "
                f"do not use placeholder brackets (got {version!r})."
            )
    return errors


def validate_production_legal_versions() -> None:
    """Fail closed at process startup when production legal versions are drafts."""
    errors = legal_configuration_errors()
    if errors:
        raise ImproperlyConfigured(" ".join(errors))


__all__ = [
    "DRAFT_VERSION_MARKERS",
    "FALLBACK_LANGUAGE_CODE",
    "LEGAL_DOCUMENTS",
    "VERSION_LABEL",
    "LegalDocument",
    "fallback_language_code",
    "get_document",
    "is_document_draft",
    "is_draft_version",
    "legal_body_template",
    "legal_configuration_errors",
    "legal_path",
    "legal_version",
    "ready_language_codes",
    "validate_production_legal_versions",
]


def registration_snapshot() -> str:
    """Bind both displayed version labels to a single registration form."""
    import json

    from django.utils.crypto import salted_hmac

    versions = [legal_version(LEGAL_DOCUMENTS[key]) for key in ("terms", "privacy")]
    return salted_hmac(
        "accounts.registration.legal.v1", json.dumps(versions), algorithm="sha256"
    ).hexdigest()
