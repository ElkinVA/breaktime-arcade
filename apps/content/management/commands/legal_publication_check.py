"""Read-only preflight for the documents used by registration."""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.content.services.legal import (
    LegalConfigurationError,
    active_languages,
    approved_translations,
    resolve_registration_versions,
)
from apps.core.legal import LEGAL_DOCUMENTS, ready_language_codes, uses_legal_crm


class Command(BaseCommand):
    help = "Check published legal versions and languages without printing document contents."

    def handle(self, *args: Any, **options: Any) -> None:
        if not uses_legal_crm():
            raise CommandError("CRM publication is disabled. Template previews cannot pass.")
        active = {row.code.lower() for row in active_languages()}
        required = ready_language_codes()
        configured = {code.lower() for code in settings.LEGAL_READY_LANGUAGES} | {"en"}
        if configured != set(required) or not configured <= active:
            raise CommandError("Check LEGAL_READY_LANGUAGES and active portal languages.")
        errors = []
        for slug in LEGAL_DOCUMENTS:
            available = approved_translations(slug, required)
            missing = [code for code in required if code not in available]
            if missing:
                errors.append(f"{slug} missing or mismatched for {', '.join(missing)}")
        if errors:
            raise CommandError(". ".join(errors))
        try:
            versions = resolve_registration_versions()
        except LegalConfigurationError as exc:
            raise CommandError("Registration documents unavailable.") from exc
        self.stdout.write(
            f"OK terms={versions.terms_version} privacy={versions.privacy_version} "
            f"languages={','.join(required)}"
        )
