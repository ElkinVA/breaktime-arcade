"""Verify the public portal against the version pinned by its operator."""

import pytest
from django.test import Client
from tests.integration.legal_helpers import draft_version, publish_version

from apps.accounts.models import User, UserLegalAcceptance
from apps.content.services.legal import publish_legal_version

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def approved_settings(settings):
    settings.LEGAL_ENFORCE_APPROVED_VERSIONS = True
    settings.LEGAL_CRM_ENABLED = False
    settings.TERMS_VERSION = "terms-1"
    settings.PRIVACY_VERSION = "privacy-1"


def test_missing_publication_never_uses_templates_or_creates_account(client: Client):
    draft_version("terms", "terms-1", body="<p>Private text</p>")
    publish_version("privacy", "privacy-1")
    page = client.get("/en/legal/terms/")
    assert page.status_code == 503
    assert b"Private text" not in page.content
    assert client.get("/en/auth/register/").status_code == 503
    assert client.post("/en/auth/register/", {"login": "invalid"}).status_code == 503
    assert not User.objects.exists()
    assert not UserLegalAcceptance.objects.exists()
    assert b"/legal/terms/" not in client.get("/en/sitemap.xml").content


def test_active_text_is_sanitized_and_archived_text_disappears(client: Client, settings):
    publish_version("terms", "terms-1", body="<p>Public terms</p><script>badScript()</script>")
    publish_version("privacy", "privacy-1")
    _, next_version = draft_version("terms", "terms-2", body="<p>New terms</p>")
    page = client.get("/en/legal/terms/")
    assert page.status_code == 200
    assert b"<p>Public terms</p>" in page.content
    assert b"badScript" not in page.content
    assert b"New terms" not in page.content
    assert client.get("/en/auth/register/").status_code == 200
    publish_legal_version(next_version)
    assert client.get("/en/legal/terms/").status_code == 503
    assert client.get("/en/auth/register/").status_code == 503
    settings.TERMS_VERSION = "terms-2"
    page = client.get("/en/legal/terms/")
    assert page.status_code == 200
    assert b"New terms" in page.content
    assert b"Public terms" not in page.content
    assert client.get("/en/auth/register/").status_code == 200
