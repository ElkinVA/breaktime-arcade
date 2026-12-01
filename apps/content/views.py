"""Public rendering for CRM-managed static content pages (§2.16.2, §2.19)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.utils.translation import get_language
from django.views.decorators.http import require_GET

from apps.catalog.services.seo import OG_LOCALES, SeoAlternate, SeoMeta
from apps.content.models import LegalDocument, LegalDocumentVersionTranslation
from apps.content.services.legal import get_published_legal_version
from apps.content.services.pages import get_cached_page
from apps.content.services.sanitize import sanitize_html
from apps.i18n.services.accept_language import select_language
from apps.i18n.services.language_registry import (
    LanguageRegistryUnavailable,
    get_active_language_codes_for_routing,
    get_active_language_codes_safely,
)


def _translation_for(
    translations: dict[str, dict[str, str]],
    language: str,
    fallback: str,
) -> tuple[str, dict[str, str]] | None:
    """Pick the requested translation, then the fallback, then any available."""
    for code in (language, fallback):
        value = translations.get(code)
        if value is not None:
            return code, value
    if translations:
        code = sorted(translations)[0]
        return code, translations[code]
    return None


def page_detail(request: HttpRequest, slug: str) -> HttpResponse:
    payload = get_cached_page(slug)
    if payload is None:
        raise Http404("Page not found")

    active_codes = tuple(get_active_language_codes_safely())
    fallback = "en" if "en" in active_codes else (active_codes[0] if active_codes else "en")
    language = str(get_language() or fallback)
    selected = _translation_for(payload["translations"], language, fallback)
    if selected is None:
        raise Http404("Page has no translation")

    _, translation = selected
    title = translation["seo_title"].strip() or translation["title"].strip()
    description = translation["seo_description"].strip()
    origin = settings.PORTAL_ORIGIN.rstrip("/")
    path = f"/{language}/pages/{payload['slug']}/"
    alternates = tuple(
        SeoAlternate(
            hreflang=code,
            url=f"{origin}/{code}/pages/{payload['slug']}/",
        )
        for code in active_codes
    ) + (
        SeoAlternate(
            hreflang="x-default",
            url=f"{origin}/{fallback}/pages/{payload['slug']}/",
        ),
    )
    seo = SeoMeta(
        title=title,
        description=description,
        canonical_url=f"{origin}{path}",
        alternates=alternates,
        og_locale=OG_LOCALES.get(language, language),
    )
    return TemplateResponse(
        request,
        "content/page.html",
        {
            "seo": seo,
            "page_title": translation["title"].strip(),
            "page_body": translation["body"],
            "page_slug": payload["slug"],
        },
    )


_LEGAL_CODES = {code for code, _label in LegalDocument.CODE_CHOICES}


def _legal_languages() -> tuple[tuple[str, ...], str]:
    active_codes = tuple(str(code).lower() for code in get_active_language_codes_safely())
    fallback = "en" if "en" in active_codes else (active_codes[0] if active_codes else "en")
    return active_codes, fallback


def _legal_translation_for(
    translations: dict[str, LegalDocumentVersionTranslation],
    language: str,
    fallback: str,
) -> tuple[str, LegalDocumentVersionTranslation] | None:
    for code in (language, fallback):
        value = translations.get(code)
        if value is not None:
            return code, value
    if translations:
        code = sorted(translations)[0]
        return code, translations[code]
    return None


def _legal_unpublished(request: HttpRequest, code: str) -> HttpResponse:
    """Explicitly state that a valid legal document has no public version."""
    label = dict(LegalDocument.CODE_CHOICES).get(code, code)
    response = TemplateResponse(
        request,
        "content/legal_unpublished.html",
        {
            "document_label": label,
            "document_code": code,
        },
        status=200,
    )
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@require_GET
def legal_detail(request: HttpRequest, slug: str) -> HttpResponse:
    """Render only the current published version of Terms or Privacy."""
    code = str(slug).strip().lower()
    if code not in _LEGAL_CODES:
        raise Http404("Legal document not found")

    version = get_published_legal_version(code)
    if version is None:
        return _legal_unpublished(request, code)

    translations: dict[str, LegalDocumentVersionTranslation] = {
        str(translation.language.code).lower(): translation
        for translation in version.translations.all()
    }
    active_codes, fallback = _legal_languages()
    active_translations = {
        code: translation for code, translation in translations.items() if code in active_codes
    }
    language = str(get_language() or fallback).lower()
    selected = _legal_translation_for(active_translations, language, fallback)
    if selected is None:
        return _legal_unpublished(request, code)

    selected_code, translation = selected
    title = translation.title.strip()
    body = sanitize_html(translation.body).strip()
    if not title or not body:
        return _legal_unpublished(request, code)

    origin = settings.PORTAL_ORIGIN.rstrip("/")
    path = f"/{language}/legal/{code}/"
    available_codes = tuple(sorted(active_translations))
    default_code = "en" if "en" in available_codes else available_codes[0]
    alternates = tuple(
        SeoAlternate(
            hreflang=alternate_code,
            url=f"{origin}/{alternate_code}/legal/{code}/",
        )
        for alternate_code in available_codes
    ) + (
        SeoAlternate(
            hreflang="x-default",
            url=f"{origin}/{default_code}/legal/{code}/",
        ),
    )
    seo = SeoMeta(
        title=title,
        description=title,
        canonical_url=f"{origin}{path}",
        alternates=alternates,
        og_locale=OG_LOCALES.get(language, language),
    )
    return TemplateResponse(
        request,
        "content/legal.html",
        {
            "seo": seo,
            "document_code": code,
            "document_title": title,
            "document_body": body,
            "version": version,
            "selected_language": selected_code,
            "requested_language": language,
            "fallback_language": selected_code if selected_code != language else "",
        },
    )


@require_GET
def legal_legacy_redirect(request: HttpRequest, slug: str) -> HttpResponse:
    """Redirect old unprefixed legal URLs to the language-prefixed page."""
    code = str(slug).strip().lower()
    if code not in _LEGAL_CODES:
        raise Http404("Legal document not found")
    try:
        active_codes = [
            str(code_value).lower() for code_value in get_active_language_codes_for_routing()
        ]
    except LanguageRegistryUnavailable:
        response = HttpResponse(status=503)
        response["Vary"] = "Accept-Language"
        return response

    chosen = select_language(request.headers.get("Accept-Language", ""), active_codes)
    if chosen is None:
        chosen = active_codes[0] if active_codes else "en"
    response = HttpResponseRedirect(f"/{chosen}/legal/{code}/")
    response["Vary"] = "Accept-Language"
    return response
