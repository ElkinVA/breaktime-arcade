"""Staging: обезличенные данные, noindex, отдельные секреты (§2.5)."""

from __future__ import annotations

from .base import env, env_bool
from .prod import *  # noqa: F403

SENTRY_ENV = env("SENTRY_ENV", "staging")
# Staging is a draft preview environment; production keeps the fail-closed gate.
LEGAL_ENFORCE_APPROVED_VERSIONS = False
BA_NOINDEX = True
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
# The staging portal is behind Basic Auth; the browser harness has no
# credentials for it. Keeping the gate enabled would make every staging import
# unpublishable. Production remains fail-closed; a dedicated staging browser
# topology/credentials is an owner decision.
BROWSER_AUTOTEST_ENABLED = env_bool("BROWSER_AUTOTEST_ENABLED", False)
PUBLISH_REQUIRE_BROWSER_AUTOTEST = env_bool("PUBLISH_REQUIRE_BROWSER_AUTOTEST", False)
