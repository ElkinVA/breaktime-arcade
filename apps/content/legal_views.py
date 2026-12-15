"""Public legal pages and legacy localization redirects."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse

from apps.catalog.services.seo import OG_LOCALES, SeoAlternate, SeoMeta
from apps.content.services.legal import approved_translations
from apps.content.services.sanitize import sanitize_html
from apps.core.legal import (
    LEGAL_DOCUMENTS,
    fallback_language_code,
    get_document,
    is_document_draft,
    legal_body_template,
    legal_version,
    ready_language_codes,
    uses_legal_crm,
)
from apps.i18n.services.accept_language import select_language
from apps.i18n.services.language_registry import get_ready_language_codes_safely


def _requested_language(request: HttpRequest) -> str:
    return str(getattr(request, "LANGUAGE_CODE", settings.LANGUAGE_CODE)).lower()


def _redirect_to(document_slug: str, language_code: str) -> HttpResponseRedirect:
    return HttpResponseRedirect(f"/{language_code}/legal/{document_slug}/")


def legal_document(request: HttpRequest, document_slug: str) -> HttpResponse:
    document = get_document(document_slug)
    if document is None:
        raise Http404("Legal document not found")

    ready = ready_language_codes()
    language = _requested_language(request)
    if language not in ready:
        # Incomplete locales are never presented as ready. The visitor gets
        # the complete fallback document rather than a 404 or translated shell.
        return _redirect_to(document.slug, fallback_language_code())

    version = legal_version(document)
    draft = is_document_draft(document)
    if getattr(settings, "LEGAL_ENFORCE_APPROVED_VERSIONS", False) and draft:
        # Defence in depth: startup/check gates should already have stopped a
        # production process with draft legal versions.
        return HttpResponse(
            "Legal documents are not approved for production.",
            status=503,
            content_type="text/plain; charset=utf-8",
        )

    title = document.title
    body = None
    if uses_legal_crm():
        published = approved_translations(document.slug, ready)
        ready = tuple(code for code in ready if code in published)
        translation = published.get(language)
        if translation is None:
            fallback = fallback_language_code()
            if fallback in published:
                redirect_response = _redirect_to(document.slug, fallback)
                redirect_response["Cache-Control"] = "no-store"
                return redirect_response
            return HttpResponse(
                "Legal document unavailable.", status=503, headers={"Cache-Control": "no-store"}
            )
        title = translation.title
        body = sanitize_html(translation.body)

    origin = settings.PORTAL_ORIGIN.rstrip("/")
    path = f"/{language}/legal/{document.slug}/"
    indexable = set(get_ready_language_codes_safely())
    alternates = tuple(
        SeoAlternate(hreflang=code, url=f"{origin}/{code}/legal/{document.slug}/")
        for code in ready
        if code in indexable
    )
    fallback = fallback_language_code()
    if fallback in ready and fallback in indexable:
        alternates += (
            SeoAlternate(
                hreflang="x-default",
                url=f"{origin}/{fallback}/legal/{document.slug}/",
            ),
        )
    seo = SeoMeta(
        title=title,
        description=title if body is not None else document.description,
        canonical_url=f"{origin}{path}",
        alternates=alternates,
        og_locale=OG_LOCALES.get(language, language),
        noindex=draft or language not in indexable or bool(getattr(settings, "BA_NOINDEX", False)),
    )
    response = TemplateResponse(
        request,
        "legal/document.html",
        {
            "seo": seo,
            "legal_document": document.slug,
            "legal_title": title,
            "published_body": body,
            "legal_version": version,
            "legal_is_draft": draft,
            "legal_body_template": legal_body_template(document, language),
            "legal_ready_languages": ready,
            "legal_path": path,
        },
    )
    if draft or body is not None:
        response["Cache-Control"] = "no-store"
    return response


def legacy_legal_redirect(request: HttpRequest, document_slug: str) -> HttpResponse:
    """Localize unprefixed legacy URLs instead of returning 404."""
    if document_slug not in LEGAL_DOCUMENTS:
        raise Http404("Legal document not found")
    ready = ready_language_codes()
    if uses_legal_crm():
        published = approved_translations(document_slug, ready)
        if published:
            ready = tuple(code for code in ready if code in published)
    cookie_name = getattr(settings, "LANGUAGE_COOKIE_NAME", "django_language")
    cookie_language = str(request.COOKIES.get(cookie_name, "")).lower()
    chosen = cookie_language if cookie_language in ready else None
    if chosen is None:
        chosen = select_language(request.headers.get("Accept-Language", ""), ready)
    if chosen not in ready:
        chosen = fallback_language_code()
    response = _redirect_to(document_slug, chosen)
    response["Vary"] = "Accept-Language, Cookie"
    return response
