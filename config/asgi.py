import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_asgi_application()

# Production processes must not start while legal documents are draft or
# unapproved. Development/staging disable this fail-closed gate explicitly.
from apps.core.legal import validate_production_legal_versions  # noqa: E402

validate_production_legal_versions()
