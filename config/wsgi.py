import contextlib
import os
from pathlib import Path

from django.core.wsgi import get_wsgi_application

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
