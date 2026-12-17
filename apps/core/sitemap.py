"""SEO-маршруты портала: sitemap-index, языковые sitemap и robots.txt (§2.19).

Источник локалей для sitemap — approved ready-набор из
``i18n.language_registry`` (en + языки с ``ui_ready_at``), а не все активные
языки. В sitemap попадают только опубликованные игры, жанры с опубликованными
играми и опубликованные ContentPage с готовым переводом (§2.15/§2.19).
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from django.conf import settings
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse

from apps.catalog.models import Game, Genre
from apps.catalog.services.seo import indexable_languages
from apps.catalog.services.slugs import public_game_slugs
from apps.content.models import ContentPage
from apps.content.services.legal import approved_translation
from apps.core.legal import LEGAL_DOCUMENTS, is_document_draft, ready_language_codes, uses_legal_crm
from apps.i18n.services.language_registry import get_ready_language_codes

FALLBACK_LANGUAGE_CODE = "en"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
XML_CONTENT_TYPE = "application/xml; charset=utf-8"
ROBOTS_CONTENT_TYPE = "text/plain; charset=utf-8"


def _origin() -> str:
    return settings.PORTAL_ORIGIN.rstrip("/")


def _absolute(path: str) -> str:
    return f"{_origin()}{path}"


def _ready_language_codes() -> list[str]:
    """Canonical/sitemap locales are the approved ready set, not every active one."""
    return get_ready_language_codes()


def _genre_location(genre: Genre, language_code: str) -> str:
    slugs = {
        translation.language.code.lower(): translation.slug
        for translation in genre.translations.all()
    }
    slug = slugs.get(language_code) or slugs.get(FALLBACK_LANGUAGE_CODE) or genre.code
    return _absolute(f"/{language_code}/genres/{slug}/")


def sitemap_index(request: HttpRequest) -> HttpResponse:
    """sitemap-index: one map per ready locale, never per merely active locale."""
    entries = "".join(
        f"<sitemap><loc>{escape(_absolute(f'/{code}/sitemap.xml'))}</loc></sitemap>"
        for code in _ready_language_codes()
    )
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<sitemapindex xmlns="{SITEMAP_NAMESPACE}">{entries}</sitemapindex>'
    )
    return HttpResponse(body, content_type=XML_CONTENT_TYPE)


def sitemap_language(request: HttpRequest) -> HttpResponse:
    """Языковая карта: главная, каталог, опубликованные игры и страницы жанров."""
    language_code = str(getattr(request, "LANGUAGE_CODE", settings.LANGUAGE_CODE)).lower()
    if language_code not in _ready_language_codes():
        raise Http404("sitemap language is not ready")

    locations = [
        _absolute(f"/{language_code}/"),
        _absolute(f"/{language_code}/games/"),
    ]
    games = (
        Game.objects.filter(status=Game.STATUS_PUBLISHED)
        .prefetch_related("translations__language")
        .order_by("id")
    )
    slugs = public_game_slugs(games, [language_code])
    locations.extend(
        _absolute(f"/{language_code}/games/{slugs[game.pk][language_code]}/")
        for game in games
        if indexable_languages(game, [language_code])
    )

    genres = (
        Genre.objects.filter(
            Q(primary_games__status=Game.STATUS_PUBLISHED)
            | Q(additional_games__status=Game.STATUS_PUBLISHED)
        )
        .distinct()
        .prefetch_related("translations__language")
        .order_by("sort_order", "code")
    )
    locations.extend(
        _genre_location(genre, language_code)
        for genre in genres
        if indexable_languages(genre, [language_code])
    )

    # Only pages translated into this language are indexed here. A fallback
    # rendering remains available at the URL, but an unlocalized fallback must
    # not create duplicate sitemap entries across every language.
    pages = (
        ContentPage.objects.filter(is_published=True)
        .prefetch_related("translations__language")
        .order_by("slug")
    )
    for page in pages:
        translation = next(
            (
                tr
                for tr in page.translations.all()
                if str(tr.language.code).lower() == language_code
                and tr.title.strip()
                and tr.body.strip()
            ),
            None,
        )
        if translation is not None:
            locations.append(_absolute(f"/{language_code}/pages/{page.slug}/"))

    # Draft legal documents are deliberately absent: they must never appear as
    # final indexed pages. Only approved versions in legally ready locales are
    # listed.
    if language_code in ready_language_codes():
        locations.extend(
            _absolute(f"/{language_code}/legal/{document.slug}/")
            for document in LEGAL_DOCUMENTS.values()
            if not is_document_draft(document)
            and (
                not uses_legal_crm()
                or approved_translation(document.slug, language_code) is not None
            )
        )

    entries = "".join(f"<url><loc>{escape(location)}</loc></url>" for location in locations)
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="{SITEMAP_NAMESPACE}">{entries}</urlset>'
    )
    return HttpResponse(body, content_type=XML_CONTENT_TYPE)


def robots_txt(request: HttpRequest) -> HttpResponse:
    """robots.txt blocks staff CRM; account/auth/play expose noindex headers."""
    lines = [
        "User-agent: *",
        # Account/auth and the play shell carry an explicit X-Robots-Tag
        # noindex; they must stay crawlable so a robot can actually read it.
        "Disallow: /crm/",
        f"Sitemap: {_absolute('/sitemap.xml')}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type=ROBOTS_CONTENT_TYPE)
