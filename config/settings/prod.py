"""Production (§2.20, Приложение B)."""

from __future__ import annotations

import os

import sentry_sdk
from django.core.exceptions import ImproperlyConfigured
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

from config.sentry_privacy import DiagnosticTransport

from .backup_validation import validate_backup_configuration
from .base import *  # noqa: F403
from .base import env, env_bool, env_list

DEBUG = False
# Fail closed: production cannot run with draft/unapproved legal versions.
LEGAL_ENFORCE_APPROVED_VERSIONS = True
ALLOWED_HOSTS = [
    *env_list("DJANGO_ALLOWED_HOSTS"),
    CANDIDATE_PREVIEW_HOST,
    f".{GAMES_DOMAIN}",
]  # noqa: F405
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 63_072_000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True


EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
# §2.10.2: проверка HIBP обязательна; при недоступности сервис fails closed.
HIBP_ENABLED = env_bool("HIBP_ENABLED", True)
# The importer records a real headless-browser report for every new version
# (see browser_autotest.py). Production still refuses a static-only report.
PUBLISH_REQUIRE_BROWSER_AUTOTEST = env_bool("PUBLISH_REQUIRE_BROWSER_AUTOTEST", True)
BROWSER_AUTOTEST_ENABLED = env_bool("BROWSER_AUTOTEST_ENABLED", True)
EMAIL_HOST = env("EMAIL_HOST")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")

BA_CSP_DIRECTIVES["img-src"] = f"'self' data: {env('CDN_BASE_URL')}".strip()  # noqa: F405

# Production DR is fail-closed: a local plaintext dump is not a completed
# backup. Do not make these settings env-overridable: a copied .env must not
# be able to turn off encryption or off-site delivery.
BACKUP_ENCRYPTION_REQUIRED = True
BACKUP_UPLOAD_REQUIRED = True
BA_BACKUP_CHECK_ENABLED = True
BACKUP_REQUIRE_RESTORE_VERIFICATION = True

# Fail at startup, not only at /readyz, when the owner-supplied DR contract is
# missing. Staging validates its own local-only contract and opts out before
# importing this module; the secretless ZIP worker never receives secrets.
if (
    os.environ.get("BA_SETTINGS_PROFILE") != "staging"
    and os.environ.get("DJANGO_SETTINGS_MODULE")
    not in {"config.settings.staging", "config.settings.build"}
    and os.environ.get("BA_RUNTIME_ROLE") != "zip-worker"
):
    backup_env = {
        **os.environ,
        "BACKUP_ENCRYPTION_REQUIRED": str(BACKUP_ENCRYPTION_REQUIRED),
        "BACKUP_UPLOAD_REQUIRED": str(BACKUP_UPLOAD_REQUIRED),
        # Presence is required in production; do not let the base default hide
        # an omitted owner-supplied key identifier.
        "BACKUP_KEY_ID": os.environ.get("BACKUP_KEY_ID", ""),
    }
    problems = validate_backup_configuration(backup_env)
    if problems:
        raise ImproperlyConfigured(
            "Production backup configuration is invalid:\n- " + "\n- ".join(problems)
        )

SENTRY_DSN = env("SENTRY_DSN")
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=env("SENTRY_ENV", "production"),
        integrations=[DjangoIntegration(), CeleryIntegration()],
        send_default_pii=False,
        release=env("SENTRY_RELEASE"),
        transport=DiagnosticTransport,
        include_local_variables=False,
        include_source_context=False,
        max_request_body_size="never",
        auto_session_tracking=False,
        send_client_reports=False,
        propagate_traces=False,
        traces_sample_rate=0.05,
    )
