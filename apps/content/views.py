"""Public rendering for CRM-managed static content pages (§2.16.2, §2.19)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.template.response import TemplateResponse
from django.utils.translation import get_language

from apps.catalog.services.seo import OG_LOCALES, SeoAlternate, SeoMeta
from apps.content.services.pages import get_cached_page
from apps.i18n.services.language_registry import (
    get_active_language_codes_safely,
    get_ready_language_codes_safely,
)


def page_detail(request: HttpRequest, slug: str) -> HttpResponse:
    payload = get_cached_page(slug)
    if payload is None:
        raise Http404("Page not found")

    # The page cache can outlive language activation changes. Apply the same
    # completeness rule as the sitemap even to previously cached entries.
    active = set(get_active_language_codes_safely())
    if not active:
        return HttpResponse(
            "Language registry unavailable.", status=503, headers={"Cache-Control": "no-store"}
        )
    translations = {
        str(code).lower(): value
        for code, value in payload["translations"].items()
        if str(code).lower() in active and value["title"].strip() and value["body"].strip()
    }
    if not translations:
        raise Http404("Page has no translation")

    language = str(get_language() or "en").lower()
    alternate_codes = [code for code in get_ready_language_codes_safely() if code in translations]
    default_code = "en" if "en" in alternate_codes else next(iter(alternate_codes), None)
    fallback = default_code or ("en" if "en" in translations else min(translations))
    translation_language = language if language in translations else fallback
    translation = translations[translation_language]
    indexable = language in alternate_codes
    canonical_language = language if indexable else (default_code or translation_language)
    title = translation["seo_title"].strip() or translation["title"].strip()
    description = translation["seo_description"].strip()
    origin = settings.PORTAL_ORIGIN.rstrip("/")
    path = f"/{canonical_language}/pages/{payload['slug']}/"
    alternates = tuple(
        SeoAlternate(
            hreflang=code,
            url=f"{origin}/{code}/pages/{payload['slug']}/",
        )
        for code in alternate_codes
    )
    if default_code:
        alternates += (
            SeoAlternate(
                hreflang="x-default",
                url=f"{origin}/{default_code}/pages/{payload['slug']}/",
            ),
        )
    seo = SeoMeta(
        title=title,
        description=description,
        canonical_url=f"{origin}{path}",
        alternates=alternates,
        og_locale=OG_LOCALES.get(translation_language, translation_language),
        noindex=not indexable,
    )
    return TemplateResponse(
        request,
        "content/page.html",
        {
            "seo": seo,
            "page_language": translation_language,
            "page_title": translation["title"].strip(),
            "page_body": translation["body"],
            "page_slug": payload["slug"],
        },
    )
