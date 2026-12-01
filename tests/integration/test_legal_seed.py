from __future__ import annotations

import pytest
from django.test import override_settings

from apps.content.management.commands.seed_legal_dev import seed_legal_documents


@pytest.mark.django_db
@override_settings(
    TERMS_VERSION="e2e-fixture-terms-v1",
    PRIVACY_VERSION="e2e-fixture-privacy-v1",
)
def test_e2e_legal_fixture_is_idempotent() -> None:
    seed_legal_documents()
    seed_legal_documents()

    from apps.content.models import LegalDocumentVersion

    assert (
        LegalDocumentVersion.objects.filter(
            document__code="terms",
            version="e2e-fixture-terms-v1",
            status=LegalDocumentVersion.STATUS_PUBLISHED,
        ).count()
        == 1
    )
    assert (
        LegalDocumentVersion.objects.filter(
            document__code="privacy",
            version="e2e-fixture-privacy-v1",
            status=LegalDocumentVersion.STATUS_PUBLISHED,
        ).count()
        == 1
    )
