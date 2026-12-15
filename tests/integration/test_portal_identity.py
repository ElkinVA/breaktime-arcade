"""Consistent public identity across localized pages, previews and delivered messages."""

import pytest
from django.core import mail
from django.template.loader import render_to_string
from django.test import Client, RequestFactory, override_settings

from apps.accounts.services.email import (
    PasswordResetDelivery,
    send_email_change_notice,
    send_password_reset_email,
)


@pytest.mark.django_db
@override_settings(PORTAL_NAME="Skip & Play", SUPPORT_EMAIL="")
def test_portal_identity_is_escaped_and_hides_seed_contact():
    client = Client()
    for path in ("/en/", "/ru/", "/en/games/", "/ru/auth/login/", "/en/legal/terms/"):
        page = client.get(path)
        assert page.status_code == 200, path
        html = page.content.decode()
        assert "Breaktime Arcade" not in html and "Skip &amp; Play" in html
        assert "support@portal.test" not in html
        if path in {"/en/", "/ru/"}:
            assert "<title>Skip &amp; Play — " in html
            assert 'property="og:site_name" content="Skip &amp; Play"' in html


@pytest.mark.django_db
@override_settings(SUPPORT_EMAIL="help@skipster.games")
def test_footer_renders_configured_support_address():
    html = Client().get("/en/").content.decode()
    assert "help@skipster.games" in html
    assert "support@portal.test" not in html


@override_settings(
    PORTAL_NAME="Skip & Play", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)
def test_mail_identity_without_request_context():
    for template in ("confirm_email", "password_reset", "security_alert"):
        html = render_to_string(f"emails/{template}.html")
        assert "Skip &amp; Play" in html and "Breaktime Arcade" not in html
    request = RequestFactory().get("/")
    send_email_change_notice("member@portal.test", request)
    delivery = PasswordResetDelivery("member@portal.test", "test-token")
    send_password_reset_email(delivery, request)
    request.LANGUAGE_CODE = "ru"
    send_password_reset_email(delivery, request)
    assert len(mail.outbox) == 3
    assert all("Skip & Play" in message.subject for message in mail.outbox)


@pytest.mark.parametrize(
    "address",
    [
        "support@portal.test",
        "nobody@EXAMPLE.ORG",
        "bad",
        "a@localhost",
        "a@[127.0.0.1]",
        "user@demo.example.net",
    ],
)
@override_settings(SUPPORT_EMAIL="")
def test_seed_and_invalid_contacts_are_not_advertised(address):
    from apps.core.branding import public_support_email

    assert public_support_email(address) == ""


@override_settings(SUPPORT_EMAIL="")
def test_localized_support_address_is_used_without_an_override():
    from apps.core.branding import public_support_email

    assert public_support_email("  aide@skipster.games ") == "aide@skipster.games"


@pytest.mark.django_db
@override_settings(
    PORTAL_NAME="Skipster & Co",
    SUPPORT_EMAIL="",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
def test_editor_title_and_fallback_contact_are_preserved():
    from apps.catalog.services.seo import home_seo
    from apps.i18n.models import TranslationEntry
    from apps.i18n.services import invalidate_language

    title = TranslationEntry.objects.get(language__code="en", namespace="home", key="meta_title")
    seed = title.value
    contact = TranslationEntry.objects.get(language__code="en", namespace="footer", key="email")
    contact.value = "team@skipster.games"
    contact.save()
    invalidate_language(title.language)
    assert home_seo("missing", ["en"], canonical_url="/en/").title.startswith("Skipster & Co — ")
    title.refresh_from_db()
    assert title.value == seed
    title.value = "Our weekly picks"
    title.save()
    invalidate_language(title.language)
    html = Client().get("/en/").content.decode()
    assert "<title>Our weekly picks</title>" in html
    assert "team@skipster.games" in html


@pytest.mark.django_db
@override_settings(PORTAL_NAME="Skip & Play </script>")
def test_catalog_brand_round_trips_in_structured_data():
    import json

    from apps.catalog.services.seo import catalog_seo

    meta = catalog_seo("en", ["en"], canonical_url="/en/games/")
    block = meta.json_ld[0]
    assert "</script>" not in block
    assert json.loads(block)["itemListElement"][0]["name"] == "Skip & Play </script>"
