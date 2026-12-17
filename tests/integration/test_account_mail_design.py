"""Account emails rendered in memory, without external mail or tracking pixels."""

from __future__ import annotations

import re

import pytest
from django.core import mail
from django.test import RequestFactory, override_settings
from django.utils import timezone
from django.utils.translation import override

from apps.accounts.models import EmailAddress, User
from apps.accounts.services.email import (
    PasswordResetDelivery,
    send_2fa_change_notice,
    send_email_change_notice,
    send_password_reset_email,
    send_verification_email,
)


@pytest.mark.django_db
@pytest.mark.parametrize("language", ["en", "ru", "de", "nl", "fr", "es"])
@override_settings(
    PORTAL_NAME="Skip & Play",
    PORTAL_ORIGIN="https://games.test",
    DEFAULT_FROM_EMAIL="robot@portal.test",
    SUPPORT_EMAIL="play@skipster.games",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
def test_account_mail_has_a_localized_alternative_and_shared_reply_address(language: str) -> None:
    user = User.objects.create_user(login="email_tester")
    member = EmailAddress.objects.create(user=user, email="member@portal.test")
    request = RequestFactory().get("/", HTTP_HOST="untrusted.test")
    request.LANGUAGE_CODE = language
    send_verification_email(user, request)
    member.verified_at = timezone.now()
    member.save()
    send_password_reset_email(PasswordResetDelivery(member.email, "test-token"), request)
    send_email_change_notice("previous@portal.test", request)
    with override(language):
        send_2fa_change_notice(user, enabled=True)
        send_2fa_change_notice(user, enabled=False)
    assert len(mail.outbox) == 5
    assert mail.outbox[3].subject != mail.outbox[4].subject
    for index, message in enumerate(mail.outbox):
        assert message.from_email == "robot@portal.test"
        assert message.to == ["previous@portal.test" if index == 2 else member.email]
        assert message.reply_to == ["play@skipster.games"]
        assert message.message()["Reply-To"] == "play@skipster.games"
        assert len(message.alternatives) == 1
        html, content_type = message.alternatives[0]
        assert content_type == "text/html"
        assert f'<html lang="{language}">' in html
        assert "Skip &amp; Play" in html
        assert "untrusted.test" not in html and "<img" not in html
        urls = re.findall(r'href="([^"]+)"', html)
        if index < 2:
            assert len(urls) == 1
            assert urls[0] in message.body
            assert urls[0].startswith(f"https://games.test/{language}/auth/")
            if language != "en":
                assert "If you did not request this link" not in html
        else:
            assert not urls
            if language != "en":
                assert "If you did not make this change" not in html


@pytest.mark.parametrize(
    "support", ["", "placeholder@portal.test", "invalid", "a@b.org\nCc:x@y.org"]
)
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_unusable_support_address_never_becomes_a_mail_header(support: str) -> None:
    with override_settings(SUPPORT_EMAIL=support):
        send_email_change_notice("previous@portal.test", RequestFactory().get("/"))
    assert not mail.outbox[0].reply_to
    assert "Reply-To" not in mail.outbox[0].message()
