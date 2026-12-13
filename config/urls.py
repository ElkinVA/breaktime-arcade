"""Корневые маршруты с языковыми префиксами (§2.6)."""

from __future__ import annotations

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.urls import include, path

from apps.content import legal_views
from apps.core import health, metrics, sitemap
from apps.core.runtime_gate import runtime_gate
from apps.crm import views as crm_views
from apps.i18n.views import root_redirect

handler404 = "apps.core.views.page_not_found"

urlpatterns = [
    # Пробы живучести без языкового префикса
    path("healthz", health.healthz, name="healthz"),
    path("readyz", health.readyz, name="readyz"),
    path("internal/metrics", metrics.metrics_view, name="internal_metrics"),
    # Internal nginx auth_request gate for public runtime hashes.
    path("internal/runtime-gate", runtime_gate, name="runtime_gate"),
    # SEO: sitemap-index и robots.txt без языкового префикса (§2.19)
    path("sitemap.xml", sitemap.sitemap_index, name="sitemap_index"),
    path("robots.txt", sitemap.robots_txt, name="robots_txt"),
    # Тема
    path("", include("apps.theme.urls")),
    # CRM (без языкового префикса, с защищённым префиксом)
    path("crm/", include("apps.crm.urls", namespace="crm")),
    # Legacy unprefixed legal URLs remain reachable and are localized instead
    # of returning 404.
    path(
        "legal/terms/",
        legal_views.legacy_legal_redirect,
        {"document_slug": "terms"},
        name="legal_terms_legacy",
    ),
    path(
        "legal/privacy/",
        legal_views.legacy_legal_redirect,
        {"document_slug": "privacy"},
        name="legal_privacy_legacy",
    ),
    # Private runtime transport is served only on CANDIDATE_PREVIEW_HOST by
    # nginx; the view rejects portal hosts explicitly.
    path(
        "candidate-runtime/<uuid:candidate_id>/<str:token>/<path:asset_path>",
        crm_views.candidate_runtime,
        name="candidate_runtime",
    ),
    path(
        "draft-runtime/<str:token>/<path:asset_path>",
        crm_views.draft_runtime,
        name="draft_runtime",
    ),
    # Публичный API v1 (same-origin, без языкового префикса)
    path("api/v1/", include("apps.gameplay.api.urls")),
    path("api/v1/", include("apps.rooms.api.urls")),
    path("api/v1/", include("apps.leaderboards.urls")),
    path("api/v1/", include("apps.ratings.api.urls")),
    path("api/v1/", include("apps.moderation.api.urls")),
]

# Языковые префиксы для публичных страниц
urlpatterns += i18n_patterns(
    # SEO: языковая карта сайта /<lang>/sitemap.xml (§2.19)
    path("sitemap.xml", sitemap.sitemap_language, name="sitemap_language"),
    # Аккаунты и кабинет
    path("auth/", include("apps.accounts.urls", namespace="accounts")),
    path("account/", include("apps.accounts.account_urls", namespace="account")),
    # CRM-managed static pages
    path("", include("apps.content.urls", namespace="content")),
    # Каталог
    path("", include("apps.catalog.urls", namespace="catalog")),
    prefix_default_language=True,
)

# Редирект корня / по Accept-Language
urlpatterns += [
    path("", root_redirect, name="root_redirect"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
