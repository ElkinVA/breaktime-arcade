"""Seed test-only legal documents for browser E2E runs.

This script is never a production migration or management command. It refuses
to run when the owner-controlled settings still contain the reserved ``draft``
value, and its text is explicitly labelled as fixture data.
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402

from apps.content.models import LegalDocument  # noqa: E402
from apps.content.services.legal import (  # noqa: E402
    active_languages,
    create_legal_draft,
    publish_legal_version,
    save_legal_translation,
)


def seed() -> None:
    versions = {
        "terms": str(settings.TERMS_VERSION or "").strip(),
        "privacy": str(settings.PRIVACY_VERSION or "").strip(),
    }
    if any(not value or value.lower() == "draft" for value in versions.values()):
        raise SystemExit(
            "Set TERMS_VERSION and PRIVACY_VERSION to non-draft E2E fixture values "
            "before running the browser suite."
        )

    languages = active_languages()
    if not languages:
        raise SystemExit("No active languages are seeded.")

    for code, label in versions.items():
        document, _created = LegalDocument.objects.get_or_create(
            code=code,
            defaults={"is_active": True},
        )
        if not document.is_active:
            document.is_active = True
            document.save(update_fields=["is_active", "updated_at"])

        existing = document.versions.filter(version=label).first()
        if existing is not None and existing.status == "published":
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
                raise SystemExit(
                    f"Published E2E fixture {code} {label} is missing languages: {missing}"
                )
            continue
        if existing is not None:
            raise SystemExit(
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
        sys.stdout.write(f"Published test-only legal fixture: {code} {label}\n")


if __name__ == "__main__":
    seed()
    sys.exit(0)
