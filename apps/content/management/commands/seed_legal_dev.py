"""Publish explicitly test-only legal fixtures in a development stack.

The command is used by browser E2E setup. It refuses to run outside DEBUG and
refuses the reserved ``draft`` settings value, so it cannot silently create
legal content in staging or production.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.content.models import LegalDocument, LegalDocumentVersion
from apps.content.services.legal import (
    active_languages,
    create_legal_draft,
    publish_legal_version,
    save_legal_translation,
)


def seed_legal_documents() -> None:
    versions = {
        "terms": str(settings.TERMS_VERSION or "").strip(),
        "privacy": str(settings.PRIVACY_VERSION or "").strip(),
    }
    if any(not value or value.lower() == "draft" for value in versions.values()):
        raise CommandError("Set TERMS_VERSION and PRIVACY_VERSION to non-draft E2E fixture values.")

    languages = active_languages()
    if not languages:
        raise CommandError("No active languages are seeded.")

    for code, label in versions.items():
        document, _created = LegalDocument.objects.get_or_create(
            code=code,
            defaults={"is_active": True},
        )
        if not document.is_active:
            document.is_active = True
            document.save(update_fields=["is_active", "updated_at"])

        existing = document.versions.filter(version=label).first()
        if existing is not None and existing.status == LegalDocumentVersion.STATUS_PUBLISHED:
            translated = {
                str(translation.language.code).lower()
                for translation in existing.translations.all()
            }
            missing = [
                str(language.code).lower()
                for language in languages
                if str(language.code).lower() not in translated
            ]
            if missing:
                raise CommandError(
                    f"Published E2E fixture {code} {label} is missing languages: {missing}"
                )
            continue
        if existing is not None:
            raise CommandError(
                f"Version {label} already exists for {code} with status {existing.status}."
            )

        draft = create_legal_draft(document, version=label)
        for language in languages:
            save_legal_translation(
                draft,
                language=language,
                title=f"Test {code} fixture ({language.code})",
                body=(
                    "<p>Test-only legal fixture for browser E2E. This is not a legal document.</p>"
                ),
            )
        publish_legal_version(draft)


class Command(BaseCommand):
    help = "Seed explicitly test-only published Terms/Privacy fixtures (development only)."

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("Refusing to seed test legal content outside DEBUG.")
        seed_legal_documents()
        self.stdout.write(self.style.SUCCESS("Test-only legal fixtures published."))
