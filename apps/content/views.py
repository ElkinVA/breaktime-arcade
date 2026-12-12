"""Public rendering for CRM-managed static content pages (§2.16.2, §2.19)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.template.response import TemplateResponse
from django.utils.translation import get_language

from apps.catalog.services.seo import OG_LOCALES, SeoAlternate, SeoMeta
from apps.content.services.pages import get_cached_page
from apps.i18n.services.language_registry import get_ready_language_codes_safely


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

    ready_codes = tuple(get_ready_language_codes_safely()) or ("en",)
    fallback = "en" if "en" in ready_codes else ready_codes[0]
    language = str(get_language() or fallback)
    translations = {str(code).lower(): value for code, value in payload["translations"].items()}
    selected = _translation_for(translations, language, fallback)
    if selected is None:
        raise Http404("Page has no translation")

    translation_language, translation = selected
    indexable = language in ready_codes and translation_language == language
    canonical_language = (
        language if indexable else (fallback if fallback in translations else translation_language)
    )
    title = translation["seo_title"].strip() or translation["title"].strip()
    description = translation["seo_description"].strip()
    origin = settings.PORTAL_ORIGIN.rstrip("/")
    path = f"/{canonical_language}/pages/{payload['slug']}/"
    alternate_codes = [code for code in ready_codes if code in translations]
    alternates = tuple(
        SeoAlternate(
            hreflang=code,
            url=f"{origin}/{code}/pages/{payload['slug']}/",
        )
        for code in alternate_codes
    )
    default_code = (
        fallback
        if fallback in alternate_codes
        else (alternate_codes[0] if alternate_codes else canonical_language)
    )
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
        og_locale=OG_LOCALES.get(language, language),
        noindex=not indexable,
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
