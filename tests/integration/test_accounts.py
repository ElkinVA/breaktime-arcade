from __future__ import annotations

import logging
import re
from datetime import timedelta

import pyotp
import pytest
from django.conf import settings
from django.contrib.auth import authenticate
from django.core import mail
from django.core.cache import cache, caches
from django.http import HttpResponse
from django.test import Client, RequestFactory, override_settings
from django.utils import timezone

from apps.accounts.models import (
    AccountToken,
    AnonymousIdentity,
    EmailAddress,
    NicknameHistory,
    NicknameReservation,
    OwnerRecoveryCode,
    RecoveryCode,
    User,
    UserProfile,
)
from apps.accounts.services.anonymous import COOKIE_NAME, get_or_create_anonymous_identity
from apps.accounts.services.profile import anonymize_user, export_account_data
from apps.accounts.services.tokens import issue_token
from apps.accounts.services.two_factor import (
    enable_totp,
    generate_owner_recovery_code,
    generate_secret,
    verify_owner_recovery_code,
    verify_recovery_code,
    verify_totp,
)
from apps.accounts.tasks import anonymize_due_accounts
from apps.core.legal import registration_snapshot

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    cache.clear()
    caches["throttle"].clear()
    yield
    cache.clear()
    caches["throttle"].clear()


@pytest.fixture(autouse=True)
def bypass_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rate limits проверяются отдельно; здесь не смешиваем их с account flow."""
    from apps.accounts.services.rate_limit import ALLOWED

    monkeypatch.setattr("apps.accounts.views.registration_attempt", lambda device, ip: ALLOWED)
    monkeypatch.setattr("apps.accounts.views.release_registration", lambda device, ip: None)
    monkeypatch.setattr("apps.accounts.views.login_attempt", lambda login, ip: ALLOWED)
    monkeypatch.setattr("apps.accounts.views.record_login_ip_failure", lambda ip: None)
    monkeypatch.setattr("apps.accounts.views.clear_login_attempts", lambda login: None)
    monkeypatch.setattr("apps.accounts.views.two_factor_attempt", lambda user_id, ip: ALLOWED)
    monkeypatch.setattr("apps.accounts.views.record_two_factor_ip_failure", lambda ip: None)
    monkeypatch.setattr("apps.accounts.views.clear_two_factor_attempts", lambda user_id: None)
    monkeypatch.setattr("apps.accounts.views.password_reset_attempt", lambda email, ip: ALLOWED)


def payload(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "login": "alice",
        "nickname": "Alice",
        "password1": "correct horse battery staple",
        "password2": "correct horse battery staple",
        "email": "alice@example.com",
        "age_confirmed": "on",
        "terms_accepted": "on",
        "legal_snapshot": registration_snapshot(),
        "privacy_accepted": "on",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_registration_view_releases_slot_for_invalid_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    released: list[str] = []
    monkeypatch.setattr(
        "apps.accounts.views.release_registration",
        lambda device, ip: released.append(device),
    )
    response = Client().post("/en/auth/register/", payload(login=""))
    assert response.status_code == 200
    assert len(released) == 1


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_registration_view_keeps_slot_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    released: list[str] = []
    monkeypatch.setattr(
        "apps.accounts.views.release_registration",
        lambda device, ip: released.append(device),
    )
    response = Client().post("/en/auth/register/", payload())
    assert response.status_code == 302
    assert released == []


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
def test_register_creates_user_profile_email_and_legal_acceptance() -> None:
    client = Client()
    response = client.post("/en/auth/register/", payload())

    assert response.status_code == 302
    user = User.objects.get(login="alice")
    assert user.check_password("correct horse battery staple")
    assert user.profile.nickname == "Alice"
    assert user.email_address.email == "alice@example.com"
    assert user.email_address.verified_at is None
    assert user.legal_acceptances.count() == 1
    assert NicknameHistory.objects.filter(user=user).count() == 1
    assert len(mail.outbox) == 1
    assert "verify-email" in mail.outbox[0].body


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
def test_register_without_email_is_allowed_and_sends_nothing() -> None:
    client = Client()
    response = client.post("/en/auth/register/", payload(email=""))

    assert response.status_code == 302
    user = User.objects.get(login="alice")
    assert not EmailAddress.objects.filter(user=user).exists()
    assert mail.outbox == []


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_register_rejects_duplicate_login_and_confusable_nickname() -> None:
    client = Client()
    assert client.post("/en/auth/register/", payload(nickname="paypal")).status_code == 302
    client.post("/en/auth/logout/")

    duplicate_login = client.post("/en/auth/register/", payload(nickname="Other"))
    assert duplicate_login.status_code == 200
    assert "login" in duplicate_login.context["form"].errors

    confusable = client.post(
        "/en/auth/register/",
        payload(login="bob", nickname="pаypal", email="bob@example.com"),
    )
    assert confusable.status_code == 200
    assert "nickname" in confusable.context["form"].errors


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_login_logout_and_profile_require_authentication() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    client.post("/en/auth/logout/")

    anonymous_profile = client.get("/en/account/")
    assert anonymous_profile.status_code == 302
    assert "/en/auth/login/" in anonymous_profile["Location"]

    login = client.post(
        "/en/auth/login/",
        {"username": "alice", "password": "correct horse battery staple"},
    )
    assert login.status_code == 302
    assert client.get("/en/account/").status_code == 200

    logout = client.post("/en/auth/logout/")
    assert logout.status_code == 302
    assert client.get("/en/account/").status_code == 302


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_login_fails_closed_when_throttle_cache_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from apps.accounts.services.rate_limit import UNAVAILABLE

    monkeypatch.setattr("apps.accounts.views.login_attempt", lambda login, ip: UNAVAILABLE)
    client = Client()
    response = client.post(
        "/en/auth/login/",
        {"username": "alice", "password": "correct horse battery staple"},
    )
    assert response.status_code == 503
    assert not response.wsgi_request.user.is_authenticated


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_login_fails_closed_for_empty_username_too(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.accounts.services.rate_limit import UNAVAILABLE

    monkeypatch.setattr("apps.accounts.views.login_attempt", lambda login, ip: UNAVAILABLE)
    client = Client()
    response = client.post("/en/auth/login/", {"username": "", "password": "x"})
    assert response.status_code == 503


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
def test_email_verification_consumes_token() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    token = re.search(r"/en/auth/verify-email/([^/]+)/", mail.outbox[0].body)
    assert token is not None

    response = client.get(f"/en/auth/verify-email/{token.group(1)}/")

    assert response.status_code == 302
    assert EmailAddress.objects.get(user__login="alice").verified_at is not None
    assert AccountToken.objects.filter(
        purpose=AccountToken.PURPOSE_EMAIL_VERIFY, used_at__isnull=False
    ).exists()


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
def test_password_reset_is_neutral_and_requires_verified_email() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    mail.outbox.clear()

    unverified = client.post("/en/auth/password-reset/", {"email": "alice@example.com"})
    assert unverified.status_code == 302
    assert mail.outbox == []

    email = EmailAddress.objects.get(user__login="alice")
    email.verified_at = timezone.now()
    email.save(update_fields=["verified_at", "updated_at"])

    client.post("/en/auth/password-reset/", {"email": "alice@example.com"})
    assert len(mail.outbox) == 1
    token = re.search(r"/en/auth/password-reset/confirm/([^/]+)/", mail.outbox[0].body)
    assert token is not None

    response = client.post(
        f"/en/auth/password-reset/confirm/{token.group(1)}/",
        {"password1": "new correct horse battery", "password2": "new correct horse battery"},
    )
    assert response.status_code == 302
    assert User.objects.get(login="alice").check_password("new correct horse battery")


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
def test_new_password_reset_request_invalidates_previous_token() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    email = EmailAddress.objects.get(user__login="alice")
    email.verified_at = timezone.now()
    email.save(update_fields=["verified_at", "updated_at"])
    mail.outbox.clear()

    client.post("/en/auth/password-reset/", {"email": "alice@example.com"})
    first = re.search(r"/en/auth/password-reset/confirm/([^/]+)/", mail.outbox[0].body)
    client.post("/en/auth/password-reset/", {"email": "alice@example.com"})
    second = re.search(r"/en/auth/password-reset/confirm/([^/]+)/", mail.outbox[1].body)
    assert first is not None and second is not None

    stale = client.get(f"/en/auth/password-reset/confirm/{first.group(1)}/")
    assert stale.status_code == 302
    assert User.objects.get(login="alice").check_password("correct horse battery staple")


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_update_and_nickname_rate_limit() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    user = User.objects.get(login="alice")
    history = NicknameHistory.objects.get(user=user)
    history.valid_from = timezone.now() - timedelta(days=31)
    history.save(update_fields=["valid_from"])

    response = client.post(
        "/en/account/edit/",
        {
            "nickname": "AliceNew",
            "email": "alice@example.com",
            "language_code": "en",
            "theme": "light",
        },
    )
    assert response.status_code == 302
    user.profile.refresh_from_db()
    assert user.profile.nickname == "AliceNew"
    assert user.profile.theme == "light"
    assert NicknameHistory.objects.filter(user=user).count() == 2

    user.profile.refresh_from_db()
    blocked = client.post(
        "/en/account/edit/",
        {
            "nickname": "AliceThird",
            "email": "alice@example.com",
            "language_code": "en",
            "theme": "dark",
        },
    )
    assert blocked.status_code == 200
    assert (
        "nickname" in blocked.context["form"].errors or blocked.context["form"].non_field_errors()
    )


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_password_change_invalidates_other_sessions() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    second = Client()
    second.post(
        "/en/auth/login/",
        {"username": "alice", "password": "correct horse battery staple"},
    )
    assert second.get("/en/account/").status_code == 200

    response = client.post(
        "/en/account/password/",
        {
            "old_password": "correct horse battery staple",
            "new_password1": "new correct horse battery",
            "new_password2": "new correct horse battery",
        },
    )
    assert response.status_code == 302
    assert client.get("/en/account/").status_code == 200
    assert second.get("/en/account/").status_code == 302


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_registration_rejects_missing_consent_and_password_mismatch() -> None:
    client = Client()
    response = client.post(
        "/en/auth/register/",
        payload(password2="different password", terms_accepted=""),
    )

    assert response.status_code == 200
    errors = response.context["form"].errors
    assert "terms_accepted" in errors
    assert "password2" in errors


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_invalid_email_and_password_reset_tokens_are_rejected() -> None:
    client = Client()

    verify = client.get("/en/auth/verify-email/not-a-token/")
    reset = client.get("/en/auth/password-reset/confirm/not-a-token/")

    assert verify.status_code == 302
    assert reset.status_code == 302
    assert not AccountToken.objects.filter(used_at__isnull=False).exists()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_registration_post_requires_csrf() -> None:
    client = Client(enforce_csrf_checks=True)

    response = client.post("/en/auth/register/", payload())

    assert response.status_code == 403


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_email_change_requires_current_password() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    client.post("/en/auth/logout/")
    client.post(
        "/en/auth/login/",
        {"username": "alice", "password": "correct horse battery staple"},
    )

    without_password = client.post(
        "/en/account/edit/",
        {
            "nickname": "Alice",
            "email": "new@example.com",
            "language_code": "en",
            "theme": "dark",
        },
    )
    assert without_password.status_code == 200
    assert EmailAddress.objects.get(user__login="alice").email == "alice@example.com"

    with_password = client.post(
        "/en/account/edit/",
        {
            "nickname": "Alice",
            "email": "new@example.com",
            "current_password": "correct horse battery staple",
            "language_code": "en",
            "theme": "dark",
        },
    )
    assert with_password.status_code == 302
    address = EmailAddress.objects.get(user__login="alice")
    assert address.email == "new@example.com"
    assert address.verified_at is None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_email_change_invalidates_password_reset_tokens() -> None:
    from apps.accounts.services.email import password_reset_token_valid

    client = Client()
    client.post("/en/auth/register/", payload())
    user = User.objects.get(login="alice")
    EmailAddress.objects.filter(user=user).update(verified_at=timezone.now())
    raw = issue_token(
        user,
        AccountToken.PURPOSE_PASSWORD_RESET,
        ttl_seconds=1800,
        email="alice@example.com",
    )

    response = client.post(
        "/en/account/edit/",
        {
            "nickname": "Alice",
            "email": "new@example.com",
            "current_password": "correct horse battery staple",
            "language_code": "en",
            "theme": "dark",
        },
    )

    assert response.status_code == 302
    assert password_reset_token_valid(raw) is False
    confirm = client.post(
        f"/en/auth/password-reset/confirm/{raw}/",
        {
            "password1": "Another strong passphrase 42",
            "password2": "Another strong passphrase 42",
        },
    )
    assert confirm.status_code == 302
    user.refresh_from_db()
    assert user.check_password("correct horse battery staple") is True


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_email_removal_invalidates_password_reset_tokens() -> None:
    from apps.accounts.services.email import password_reset_token_valid

    client = Client()
    client.post("/en/auth/register/", payload())
    user = User.objects.get(login="alice")
    EmailAddress.objects.filter(user=user).update(verified_at=timezone.now())
    raw = issue_token(
        user,
        AccountToken.PURPOSE_PASSWORD_RESET,
        ttl_seconds=1800,
        email="alice@example.com",
    )

    response = client.post(
        "/en/account/edit/",
        {
            "nickname": "Alice",
            "email": "",
            "current_password": "correct horse battery staple",
            "language_code": "en",
            "theme": "dark",
        },
    )

    assert response.status_code == 302
    assert not EmailAddress.objects.filter(user=user).exists()
    assert password_reset_token_valid(raw) is False


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_reset_confirm_rechecks_current_email_even_for_live_token() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    user = User.objects.get(login="alice")
    EmailAddress.objects.filter(user=user).update(verified_at=timezone.now())
    raw = issue_token(
        user,
        AccountToken.PURPOSE_PASSWORD_RESET,
        ttl_seconds=1800,
        email="alice@example.com",
    )
    # Bypass the invalidation path on purpose: the confirm check must reject.
    EmailAddress.objects.filter(user=user).update(email="attacker@example.com", verified_at=None)

    confirm = client.post(
        f"/en/auth/password-reset/confirm/{raw}/",
        {
            "password1": "Another strong passphrase 42",
            "password2": "Another strong passphrase 42",
        },
    )

    assert confirm.status_code == 302
    user.refresh_from_db()
    assert user.check_password("correct horse battery staple") is True


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_account_export_and_deletion_request_cancel() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    export = client.get("/en/account/export/")
    assert export.status_code == 200
    assert b"alice" in export.content

    response = client.post(
        "/en/account/delete/",
        {"password": "correct horse battery staple", "confirmation": "DELETE"},
    )
    assert response.status_code == 302
    user = User.objects.get(login="alice")
    assert user.profile.deletion_requested_at is not None

    cancel = client.post("/en/account/delete/cancel/")
    assert cancel.status_code == 302
    user.profile.refresh_from_db()
    assert user.profile.deletion_requested_at is None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_anonymous_identity_cookie_is_signed_and_reused() -> None:
    request = RequestFactory().get("/en/games/")
    response = HttpResponse()
    first = get_or_create_anonymous_identity(request, response)
    cookie = response.cookies[COOKIE_NAME].value
    assert AnonymousIdentity.objects.count() == 1

    request.COOKIES[COOKIE_NAME] = cookie
    second = get_or_create_anonymous_identity(request, HttpResponse())
    assert second.pk == first.pk
    assert AnonymousIdentity.objects.count() == 1


@pytest.mark.django_db
def test_anonymize_user_removes_pii_and_reserves_nickname() -> None:
    user = User.objects.create_user(login="alice", password="correct horse battery staple")
    UserProfile.objects.create(
        user=user,
        nickname="Alice",
        nickname_skeleton="alice",
    )
    EmailAddress.objects.create(user=user, email="alice@example.com")
    NicknameHistory.objects.create(user=user, nickname="Alice", nickname_skeleton="alice")
    issue_token(
        user,
        AccountToken.PURPOSE_PASSWORD_RESET,
        ttl_seconds=1800,
        email="alice@example.com",
    )

    anonymize_user(user)

    assert not UserProfile.objects.filter(user=user).exists()
    assert not EmailAddress.objects.filter(user=user).exists()
    assert not AccountToken.objects.filter(user=user).exists()
    assert NicknameReservation.objects.count() == 1
    user.refresh_from_db()
    assert user.is_active is False
    assert user.login.startswith("deleted-")


@pytest.mark.django_db
def test_tombstone_cannot_authenticate_with_password_totp_or_recovery_code() -> None:
    password = "correct horse battery staple"
    user = User.objects.create_user(login="creduser", password=password)
    user.is_staff = True
    user.is_superuser = True
    user.save(update_fields=["is_staff", "is_superuser"])
    UserProfile.objects.create(user=user, nickname="CredUser", nickname_skeleton="creduser")

    secret = generate_secret()
    recovery_codes = enable_totp(user, secret, pyotp.TOTP(secret).now())
    owner_recovery_code = generate_owner_recovery_code(user)
    original_login = user.login
    assert RecoveryCode.objects.filter(user=user).count() == len(recovery_codes)
    assert OwnerRecoveryCode.objects.filter(user=user).exists()

    anonymize_user(user)

    user.refresh_from_db()
    # Password hash is unusable and the deleted-account login cannot log in.
    assert not user.check_password(password)
    assert user.has_usable_password() is False
    assert authenticate(request=None, login=original_login, password=password) is None

    # Every 2FA credential is gone and every verification path fails closed.
    assert user.totp_secret == ""
    assert user.totp_confirmed_at is None
    assert user.totp_last_counter is None
    assert not RecoveryCode.objects.filter(user=user).exists()
    assert not OwnerRecoveryCode.objects.filter(user=user).exists()
    assert verify_totp(user, pyotp.TOTP(secret).now()) is False
    assert verify_recovery_code(user, recovery_codes[0]) is False
    assert verify_owner_recovery_code(user, owner_recovery_code) is False

    # Export payload shape stays stable and never carries credentials.
    payload = export_account_data(user)
    assert set(payload) == {
        "login",
        "created_at",
        "profile",
        "email",
        "legal_acceptances",
    }
    assert "password" not in payload
    assert "totp_secret" not in payload
    assert "recovery_codes" not in payload


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_anonymize_due_accounts_processes_expired_window() -> None:
    user = User.objects.create_user(login="dueuser", password="correct horse battery staple")
    profile = UserProfile.objects.create(
        user=user,
        nickname="DueUser",
        nickname_skeleton="dueuser",
        deletion_requested_at=timezone.now() - timedelta(days=8),
    )

    assert anonymize_due_accounts() == 1
    assert not UserProfile.objects.filter(pk=profile.pk).exists()
    user.refresh_from_db()
    assert user.is_active is False


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PORTAL_ORIGIN="https://portal.example.test:8543/",
)
def test_account_links_use_portal_and_are_not_cached() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    origin = "https://portal.example.test:8543"
    verify = mail.outbox[0].body.split()[-1]
    assert verify.startswith(origin + "/en/auth/verify-email/")
    response = client.get(verify.removeprefix(origin))
    assert "no-store" in response["Cache-Control"]
    client.post("/en/auth/password-reset/", {"email": "alice@example.com"})
    reset = mail.outbox[1].body.split()[-1]
    assert reset.startswith(origin + "/en/auth/password-reset/confirm/")
    response = client.get(reset.removeprefix(origin))
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
@pytest.mark.parametrize("timeout", [True, False])
def test_smtp_failure_keeps_account_and_neutral_response(
    timeout: bool, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(logging.getLogger("apps"), "propagate", True)

    def unavailable(self: object, **kwargs: object) -> int:
        if timeout:
            raise TimeoutError("private SMTP response")
        return 0

    monkeypatch.setattr("apps.accounts.services.email.EmailMultiAlternatives.send", unavailable)
    client = Client()
    assert client.post("/en/auth/register/", payload()).status_code == 302
    email = EmailAddress.objects.get(user__login="alice")
    assert email.verified_at is None
    email.verified_at = timezone.now()
    email.save(update_fields=["verified_at"])
    known = client.post("/en/auth/password-reset/", {"email": email.email})
    unknown = client.post("/en/auth/password-reset/", {"email": "missing@example.com"})
    assert known.status_code == unknown.status_code == 302
    assert known["Location"] == unknown["Location"] == "/en/auth/login/"
    assert "account.email.verification_send_failed" in caplog.text
    assert "account.email.password_reset_send_failed" in caplog.text
    assert "private SMTP response" not in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, expected",
    [
        ("/en/games/probe/leaderboard/?page=2", "/en/games/probe/leaderboard/?page=2"),
        ("https://example.org/", "/en/account/"),
        ("//example.org/", "/en/account/"),
    ],
)
def test_registration_return_target(target: str, expected: str) -> None:
    response = Client().post("/en/auth/register/", payload(next=target, email=""))
    assert response.status_code == 302
    assert response["Location"] == expected


@pytest.mark.django_db
def test_auth_switch_keeps_game_destination_and_language() -> None:
    target = "/ru/games/neon-snake/leaderboard/?page=2"
    client = Client()
    for path in ("login", "register"):
        response = client.get(f"/ru/auth/{path}/", {"next": target})
        html = response.content.decode()
        assert f'name="next" value="{target}"' in html
        assert "next=%2Fru%2Fgames%2Fneon-snake%2Fleaderboard%2F%3Fpage%3D2" in html
        assert "Логин" in html
    assert "Repeat password" in client.get("/en/auth/register/").content.decode()


@pytest.mark.django_db
@override_settings(
    CACHES=LOCMEM_CACHES, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)
def test_russian_recovery_keeps_language_and_neutral_response() -> None:
    client = Client()
    registered = client.post("/ru/auth/register/", payload())
    assert registered.status_code == 302
    assert "Подтверждение почты" in mail.outbox[0].subject
    assert "/ru/auth/verify-email/" in mail.outbox[0].body
    email = EmailAddress.objects.get(user__login="alice")
    email.verified_at = timezone.now()
    email.save(update_fields=["verified_at", "updated_at"])
    mail.outbox.clear()
    client.logout()
    for address in ("missing@example.com", "alice@example.com"):
        response = client.post("/ru/auth/password-reset/", {"email": address}, follow=True)
        assert response.status_code == 200
        assert "запрос на восстановление принят" in response.content.decode()
        assert address not in response.content.decode()
    assert len(mail.outbox) == 1
    assert "Восстановление пароля" in mail.outbox[0].subject
    link = re.search(r"/ru/auth/password-reset/confirm/[^/]+/", mail.outbox[0].body)
    assert link is not None
    form = client.get(link.group()).content.decode()
    assert "Задайте новый пароль" in form
    assert form.count('autocomplete="new-password"') == 2
    result = client.post(
        link.group(),
        {"password1": "new correct horse battery", "password2": "new correct horse battery"},
        follow=True,
    )
    assert "Войдите с новым паролем" in result.content.decode()
    expired = client.get(link.group(), follow=True).content.decode()
    assert "Ссылка недействительна или истекла" in expired
    assert 'role="alert"' in expired


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_preferences_and_consent_history() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    profile = UserProfile.objects.get(user__login="alice")
    fields = {
        "email": "alice@example.com",
        "language_code": "ru",
        "theme": "light",
        "marketing_consent": "on",
    }
    saved = client.post("/en/account/edit/", fields)
    assert saved.status_code == 302
    assert saved["Location"] == "/ru/account/"
    assert saved.cookies["ba_theme"].value == "light"
    profile.refresh_from_db()
    assert profile.language and profile.language.code == "ru"
    assert profile.marketing_consent_at is not None
    granted = timezone.now() - timedelta(days=5)
    UserProfile.objects.filter(pk=profile.pk).update(marketing_consent_at=granted)
    invalid = client.post("/ru/account/edit/", {**fields, "theme": "invalid"})
    assert invalid.status_code == 200 and "ba_theme" not in invalid.cookies
    fields.update(language_code="", theme="dark")
    assert client.post("/ru/account/edit/", fields).status_code == 302
    profile.refresh_from_db()
    assert profile.language is None and profile.theme == "dark"
    assert profile.marketing_consent_at == granted
    fields.pop("marketing_consent")
    fields.pop("theme")
    assert client.post("/ru/account/edit/", fields).status_code == 302
    profile.refresh_from_db()
    assert profile.marketing_consent_at is None
    assert profile.theme == "dark"


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
@pytest.mark.parametrize("timeout", [False, True])
def test_failed_resend_keeps_last_delivered_link(monkeypatch, caplog, timeout):
    monkeypatch.setattr(logging.getLogger("apps"), "propagate", True)
    client = Client()
    assert client.post("/en/auth/register/", payload()).status_code == 302
    link = mail.outbox[0].body.split()[-1]

    def unavailable(self, **kwargs):
        if timeout:
            raise TimeoutError("SMTP unavailable")
        return 0

    monkeypatch.setattr("apps.accounts.services.email.EmailMultiAlternatives.send", unavailable)
    assert client.post("/en/auth/resend-verification/").status_code == 302
    assert "account.email.resend_failed" in caplog.text
    from urllib.parse import urlsplit

    client.get(urlsplit(link).path)
    assert EmailAddress.objects.get(user__login="alice").verified_at is not None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_successful_resend_retires_only_previous_link() -> None:
    from urllib.parse import urlsplit

    client = Client()
    assert client.post("/en/auth/register/", payload()).status_code == 302
    assert client.post("/en/auth/resend-verification/").status_code == 302
    first, second = (urlsplit(msg.body.split()[-1]).path for msg in mail.outbox)
    client.get(first)
    assert EmailAddress.objects.get(user__login="alice").verified_at is None
    client.get(second)
    assert EmailAddress.objects.get(user__login="alice").verified_at is not None


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("code", "login_label", "password_label", "reset_heading"),
    [
        ("en", "Log in", "Password", "Password recovery"),
        ("ru", "Войти", "Пароль", "Восстановление пароля"),
        ("de", "Anmelden", "Passwort", "Passwort wiederherstellen"),
        ("fr", "Se connecter", "Mot de passe", "Récupération du mot de passe"),
        ("es", "Iniciar sesión", "Contraseña", "Recuperar contraseña"),
        ("nl", "Inloggen", "Wachtwoord", "Wachtwoord herstellen"),
    ],
)
@override_settings(
    CACHES=LOCMEM_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    LEGAL_READY_LANGUAGES=("en",),
)
def test_localized_account_journey(
    code: str, login_label: str, password_label: str, reset_heading: str
) -> None:
    from django.utils.translation import override, pgettext

    def expected(message: str) -> str:
        with override(code):
            value = pgettext("account", message)
        if code != "en":
            assert value != message
        return value

    client = Client()
    prefix = f"/{code}/auth/"
    login = client.get(prefix + "login/").content.decode()
    assert f">{login_label}</h1>" in login
    assert password_label in login
    if code != "en":
        assert "Skip to content" not in login
        assert "All rights reserved." not in login
        assert "Privacy Notice" not in login
    assert expected("Forgot password?") in login
    register = client.get(prefix + "register/").content.decode()
    assert ('data-testid="legal-language-note"' in register) == (code != "en")
    assert expected("Repeat password") in register
    assert reset_heading in client.get(prefix + "password-reset/").content.decode()
    invalid = client.post(prefix + "login/", {"username": "nobody", "password": "incorrect"})
    assert (
        expected("The login or password is incorrect.")
        in invalid.context["form"].non_field_errors()
    )
    errors = client.post(prefix + "register/", payload(login="??bad", password2="different"))
    assert expected("Passwords do not match.") in errors.context["form"].errors["password2"]
    assert (
        expected("Use only a-z, 0-9, _, . and - in your login.")
        in errors.context["form"].errors["login"]
    )
    assert client.post(prefix + "register/", payload()).status_code == 302
    assert mail.outbox[0].subject == expected("Confirm your {portal} email").format(
        portal=settings.PORTAL_NAME
    )
    link = re.search(prefix + r"verify-email/[^/]+/", mail.outbox[0].body)
    assert link
    client.logout()
    assert client.get(link.group()).status_code == 302
    mail.outbox.clear()
    for address in ("missing@example.com", "alice@example.com"):
        response = client.post(prefix + "password-reset/", {"email": address}, follow=True)
        text = response.content.decode()
        assert (
            expected("If this address is verified, your password reset request has been accepted.")
            in text
        )
        assert address not in text
    assert len(mail.outbox) == 1
    assert mail.outbox[0].subject == expected("Reset your {portal} password").format(
        portal=settings.PORTAL_NAME
    )
    link = re.search(prefix + r"password-reset/confirm/[^/]+/", mail.outbox[0].body)
    assert link
    assert expected("Set a new password") in client.get(link.group()).content.decode()
    new_password = "new correct horse battery"
    changed = client.post(
        link.group(), {"password1": new_password, "password2": new_password}, follow=True
    )
    assert expected("Password changed. Log in with your new password.") in changed.content.decode()
    expired = client.get(link.group(), follow=True)
    assert expected("This link is invalid or has expired.") in expired.content.decode()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_deletion_retry_cannot_restart_or_reopen_window() -> None:
    client = Client()
    client.post("/en/auth/register/", payload())
    profile = UserProfile.objects.get(user__login="alice")
    request = {"password": "correct horse battery staple", "confirmation": "DELETE"}
    for days in (2, 8):
        original = timezone.now() - timedelta(days=days)
        UserProfile.objects.filter(pk=profile.pk).update(deletion_requested_at=original)
        response = client.post("/en/account/delete/", request, follow=True)
        profile.refresh_from_db()
        assert profile.deletion_requested_at == original
        assert ("Cancel deletion" in response.content.decode()) == (days == 2)
    expired = client.post("/en/account/delete/cancel/", follow=True)
    assert "The cancellation period has ended." in expired.content.decode()
    profile.refresh_from_db()
    assert profile.deletion_requested_at == original


@pytest.mark.django_db
@pytest.mark.parametrize("code", ["en", "de", "es", "fr", "ru", "nl"])
@override_settings(
    CACHES=LOCMEM_CACHES, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)
def test_localized_profile_and_cancel(code: str) -> None:
    from html import unescape

    from django.utils.translation import override, pgettext

    client = Client()
    assert client.post("/en/auth/register/", payload()).status_code == 302
    prefix = f"/{code}/account/"
    saved = client.post(
        "/en/account/edit/",
        {"language_code": code, "theme": "light", "email": "alice@example.com"},
        follow=True,
    )
    assert saved.redirect_chain[-1][0] == prefix
    with override(code):

        def text(message: str) -> str:
            return pgettext("account", message)

        assert text("Profile updated.") in unescape(saved.content.decode())
        assert text("Light") in saved.content.decode()
        for path, label in [
            ("", "Export data"),
            ("edit/", "Current password (to change email)"),
            ("password/", "Save password"),
            ("delete/", "Type DELETE"),
        ]:
            page = client.get(prefix + path)
            assert page.status_code == 200
            assert text(label) in unescape(page.content.decode())
        if code != "en":
            assert "My games" not in saved.content.decode()
        request = {"password": "correct horse battery staple", "confirmation": "DELETE"}
        invalid = client.post(prefix + "delete/", {**request, "confirmation": "no"})
        assert text("Type DELETE to confirm.") in unescape(invalid.content.decode())
        pending = client.post(prefix + "delete/", request, follow=True)
        assert text("Cancel deletion") in unescape(pending.content.decode())
        cancelled = client.post(prefix + "delete/cancel/", follow=True)
        assert text("Deletion request cancelled.") in unescape(cancelled.content.decode())
        assert UserProfile.objects.get(user__login="alice").deletion_requested_at is None
