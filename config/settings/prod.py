"""Production (§2.20, Приложение B)."""

from __future__ import annotations

import os

import sentry_sdk
from django.core.exceptions import ImproperlyConfigured
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

from .backup_validation import validate_backup_configuration
from .base import *  # noqa: F403
from .base import env, env_bool, env_list

DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 63_072_000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

STORAGES["staticfiles"]["BACKEND"] = (  # noqa: F405
    "apps.core.storage.BAStaticFilesStorage"
)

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
# backup. Do not make these settings env-overridable: a copied .env must not be
# able to turn off encryption or off-site delivery. The owner supplies the
# target/passphrase (ARCADE-BACKUP-TARGET-001).
BACKUP_ENCRYPTION_REQUIRED = True
BACKUP_UPLOAD_REQUIRED = True
# Production readiness must not be green because an operator disabled the
# check or because only a local (non-off-site) copy exists.
BA_BACKUP_CHECK_ENABLED = True
BACKUP_REQUIRE_RESTORE_VERIFICATION = True

# Fail at startup, not only at /readyz, when the owner-supplied DR contract is
# missing. Staging tests its own contract; the secretless ZIP worker never
# receives backup secrets and validates only its own allowlist.
if (
    os.environ.get("BA_SETTINGS_PROFILE") != "staging"
    and os.environ.get("DJANGO_SETTINGS_MODULE") != "config.settings.staging"
    and os.environ.get("BA_RUNTIME_ROLE") != "zip-worker"
):
    # Validate the forced production values, not a copied .env that tries to
    # turn encryption/upload off.
    backup_env = {
        **os.environ,
        "BACKUP_ENCRYPTION_REQUIRED": str(BACKUP_ENCRYPTION_REQUIRED),
        "BACKUP_UPLOAD_REQUIRED": str(BACKUP_UPLOAD_REQUIRED),
        "BACKUP_KEY_ID": str(BACKUP_KEY_ID),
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
        traces_sample_rate=0.05,
    )
