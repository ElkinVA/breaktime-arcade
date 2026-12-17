"""Read-only preflight against portal contacts and effective SMTP settings."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client

from apps.i18n.models import Language, TranslationEntry
from apps.i18n.services.dictionary import invalidate_language

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def configured(settings, monkeypatch):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST = "smtp.skipster.games"
    settings.EMAIL_PORT = 587
    settings.EMAIL_USE_TLS = True
    settings.EMAIL_USE_SSL = False
    settings.EMAIL_HOST_USER = "private-user"
    settings.EMAIL_HOST_PASSWORD = "private-password"
    settings.DEFAULT_FROM_EMAIL = "sender@skipster.games"
    settings.SUPPORT_EMAIL = "contact@skipster.games"
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    monkeypatch.setattr("smtplib.SMTP", lambda *a, **kw: pytest.fail("unexpected SMTP connection"))


def check():
    out = StringIO()
    call_command("mail_publication_check", stdout=out)
    return out.getvalue()


def test_override_and_relay_without_auth(settings):
    assert "delivery untested" in check()
    settings.EMAIL_HOST_USER = settings.EMAIL_HOST_PASSWORD = ""
    assert "OK mail configuration" in check()


def test_postbox_requires_authenticated_starttls(settings):
    settings.EMAIL_HOST = "postbox.cloud.yandex.net"
    assert "delivery untested" in check()
    settings.EMAIL_PORT = 465
    with pytest.raises(CommandError, match="EMAIL_PORT"):
        check()
    settings.EMAIL_PORT = 587
    settings.EMAIL_HOST_USER = settings.EMAIL_HOST_PASSWORD = ""
    for host in ("postbox.cloud.yandex.net", "POSTBOX.Cloud.Yandex.NET."):
        settings.EMAIL_HOST = host
        with pytest.raises(CommandError, match="EMAIL_USER/EMAIL_PASSWORD"):
            check()


def test_published_contacts_follow_footer_fallback(settings):
    settings.SUPPORT_EMAIL = ""
    rows = TranslationEntry.objects.filter(namespace="footer", key="email")
    rows.update(status="draft")
    rows.filter(language__code="en").update(status="published", value="help@skipster.games")
    for language in Language.objects.all():
        invalidate_language(language)
    assert "OK mail configuration" in check()
    assert b"help@skipster.games" in Client().get("/ru/").content
    rows.filter(language__code="en").update(value="new@skipster.games")
    with pytest.raises(CommandError, match="support cache mismatch"):
        check()
    assert b"help@skipster.games" in Client().get("/ru/").content
    invalidate_language(Language.objects.get(code="en"))
    assert "OK mail configuration" in check()
    assert b"new@skipster.games" in Client().get("/ru/").content
    TranslationEntry.objects.update_or_create(
        language=Language.objects.get(code="ru"),
        namespace="footer",
        key="email",
        defaults={"status": "published", "value": "help@portal.test"},
    )
    with pytest.raises(CommandError, match="support missing for ru"):
        check()
    settings.SUPPORT_EMAIL = "help@skipster.games"
    assert "OK mail configuration" in check()


def test_no_active_languages_is_not_a_pass():
    Language.objects.update(is_active=False)
    with pytest.raises(CommandError, match="active English"):
        check()


@pytest.mark.parametrize(
    ("key", "bad", "issue"),
    [
        ("EMAIL_BACKEND", "django.core.mail.backends.locmem.EmailBackend", "EMAIL_BACKEND"),
        ("EMAIL_HOST", "mailpit", "EMAIL_HOST"),
        ("EMAIL_HOST", "mailpit.skipster.games", "EMAIL_HOST"),
        ("EMAIL_HOST", "smtp.example.org", "EMAIL_HOST"),
        ("EMAIL_HOST", "https://smtp.skipster.games", "EMAIL_HOST"),
        ("EMAIL_PORT", 0, "EMAIL_PORT"),
        ("EMAIL_USE_TLS", False, "STARTTLS"),
        ("EMAIL_USE_SSL", True, "STARTTLS"),
        ("EMAIL_HOST_USER", "", "EMAIL_USER"),
        ("EMAIL_HOST_PASSWORD", " ", "EMAIL_PASSWORD"),
        ("DEFAULT_FROM_EMAIL", "draft@portal.test", "DEFAULT_FROM_EMAIL"),
        ("SUPPORT_EMAIL", "private@portal.test", "support missing"),
    ],
)
def test_bad_configuration_does_not_disclose_values(settings, key, bad, issue):
    setattr(settings, key, bad)
    with pytest.raises(CommandError) as error:
        check()
    message = str(error.value)
    assert issue in message
    assert "@" not in message and "private" not in message and "skipster.games" not in message
