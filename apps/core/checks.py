"""Production system checks for fail-closed launch gates."""

from __future__ import annotations

from typing import Any

from django.core.checks import Error, register

from apps.core.legal import legal_configuration_errors

LEGAL_CHECK_IDS = {
    "TERMS_VERSION": "core.E001",
    "PRIVACY_VERSION": "core.E002",
}


@register()
def legal_versions_check(
    app_configs: object = None,
    **kwargs: Any,
) -> list[Error]:
    """Block production deployment while legal versions are draft/unapproved."""
    errors: list[Error] = []
    for message in legal_configuration_errors():
        setting = message.split(" ", 1)[0]
        errors.append(
            Error(
                message,
                id=LEGAL_CHECK_IDS.get(setting, "core.E003"),
                hint=(
                    "Set TERMS_VERSION and PRIVACY_VERSION to the approved published "
                    "labels before deploying to production."
                ),
            )
        )
    return errors
