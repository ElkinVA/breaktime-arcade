import contextlib
import os
from pathlib import Path

from django.core.wsgi import get_wsgi_application
from django.template.loader import get_template
from django.urls import resolve, reverse
from django.utils.translation import override

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

_metrics_dir = os.environ.get("PROMETHEUS_MULTIPROC_DIR", "").strip()
if _metrics_dir:
    with contextlib.suppress(OSError):
        Path(_metrics_dir).mkdir(mode=0o700, parents=True, exist_ok=True)

application = get_wsgi_application()

# Production processes must not start while legal documents are draft or
# unapproved. Development/staging disable this fail-closed gate explicitly.
from apps.core.legal import validate_production_legal_versions  # noqa: E402

validate_production_legal_versions()

# Each Gunicorn worker has its own resolver. A readiness probe may reach
# just one of them, leaving other workers to import routes under traffic.
resolve("/healthz")


def _prepare_catalog() -> None:
    # Each worker compiles the shared templates once. Do not render a page,
    # load user data or populate shared caches before the first request.
    with override("en"):
        reverse("catalog:game_list")
        for template in (
            "base.html",
            "partials/header.html",
            "partials/footer.html",
            "partials/language_switcher.html",
            "partials/messages.html",
            "partials/theme_toggle.html",
            "partials/seo_meta.html",
            "catalog/game_list.html",
            "catalog/_game_cards.html",
            "catalog/_card_grid.html",
            "components/pagination.html",
        ):
            get_template(template)


_prepare_catalog()
