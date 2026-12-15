"""Verify the public portal against the version pinned by its operator."""

import pytest
from django.test import Client
from django.utils import timezone
from tests.integration.legal_helpers import draft_version, publish_version

from apps.accounts.models import User, UserLegalAcceptance
from apps.content.services.legal import publish_legal_version
from apps.i18n.models import Language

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


def test_russian_publication_covers_links_metadata_and_registration(client: Client, settings):
    settings.LEGAL_READY_LANGUAGES = ("en", "ru")
    Language.objects.filter(code="ru").update(ui_ready_at=timezone.now())
    publish_version("terms", "terms-1")
    publish_version("privacy", "privacy-1")
    page = client.get("/ru/legal/terms/")
    assert page.status_code == 200
    body = page.content.decode()
    assert "Test terms (ru)" in body and "Версия документа" in body
    assert 'hreflang="ru"' in body and 'hreflang="en"' in body
    assert "Опубликовано" in body
    form = client.get("/ru/auth/register/")
    assert form.status_code == 200
    assert 'href="/ru/legal/privacy/"' in form.content.decode()
    assert "Документы на английском" not in form.content.decode()
    sitemap = client.get("/ru/sitemap.xml")
    assert sitemap.status_code == 200
    assert b"/ru/legal/privacy/" in sitemap.content
    assert b"/ru/legal/terms/" in sitemap.content


def test_missing_translation_cannot_be_advertised_or_accepted(client: Client, settings):
    settings.LEGAL_READY_LANGUAGES = ("en", "ru")
    Language.objects.filter(code="ru").update(ui_ready_at=timezone.now())
    publish_version("terms", "terms-1", languages=[Language.objects.get(code="en")])
    publish_version("privacy", "privacy-1")
    english = client.get("/en/legal/terms/")
    assert english.status_code == 200
    assert b'rel="alternate" hreflang="ru"' not in english.content
    sitemap = client.get("/ru/sitemap.xml")
    assert sitemap.status_code == 200
    assert b"/ru/legal/privacy/" in sitemap.content
    assert b"/ru/legal/terms/" not in sitemap.content
    page = client.get("/ru/legal/terms/")
    assert page.status_code == 302 and page["Location"] == "/en/legal/terms/"
    assert client.get("/legal/terms/", HTTP_ACCEPT_LANGUAGE="ru")["Location"] == "/en/legal/terms/"
    assert client.get("/ru/auth/register/").status_code == 503
    assert client.post("/ru/auth/register/", {"login": "invalid"}).status_code == 503
    assert not User.objects.exists()


def test_publication_check_uses_real_translations_and_versions(settings):
    from io import StringIO

    from django.core.management import call_command
    from django.core.management.base import CommandError

    settings.LEGAL_READY_LANGUAGES = ("en", "ru")
    publish_version("terms", "terms-1")
    with pytest.raises(CommandError, match="privacy missing"):
        call_command("legal_publication_check")
    publish_version("privacy", "privacy-1")
    out = StringIO()
    call_command("legal_publication_check", stdout=out)
    assert out.getvalue().strip() == "OK terms=terms-1 privacy=privacy-1 languages=en,ru"
    settings.TERMS_VERSION = "wrong"
    with pytest.raises(CommandError, match="terms missing"):
        call_command("legal_publication_check")
    settings.LEGAL_READY_LANGUAGES = ("en", "zzz")
    with pytest.raises(CommandError, match="LEGAL_READY_LANGUAGES"):
        call_command("legal_publication_check")
    settings.LEGAL_ENFORCE_APPROVED_VERSIONS = False
    with pytest.raises(CommandError, match="Template previews"):
        call_command("legal_publication_check")


def test_translation_can_be_read_before_locale_is_indexable(client: Client, settings):
    settings.LEGAL_READY_LANGUAGES = ("en", "ru")
    Language.objects.filter(code="ru").update(ui_ready_at=None)
    publish_version("terms", "terms-1")
    page = client.get("/ru/legal/terms/")
    assert page.status_code == 200
    assert b"Test terms (ru)" in page.content
    assert b'content="noindex,follow"' in page.content
    assert b'rel="alternate" hreflang="ru"' not in page.content
    assert b'rel="alternate" hreflang="en"' in page.content
