"""Подтверждение email и нейтральное восстановление пароля."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.http import HttpRequest
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override, pgettext

from apps.accounts.models import AccountToken, EmailAddress, User
from apps.accounts.services.tokens import (
    consume_token,
    find_token,
    invalidate_tokens,
    issue_token,
)
from apps.core.branding import public_mailbox


def _send_account_message(
    *,
    recipient: str,
    subject: str,
    body: str,
    template: str,
    action_url: str = "",
    fail_silently: bool = False,
) -> int:
    # Only the operator's configured mailbox may receive replies. Never take
    # a header from a translation or from request data.
    reply = public_mailbox(settings.SUPPORT_EMAIL)
    email = EmailMultiAlternatives(
        subject=subject,
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
        reply_to=[reply] if reply else [],
    )
    html = render_to_string(
        f"emails/{template}.html",
        {"subject": subject, "message": body, "action_url": action_url},
    )
    email.attach_alternative(html, "text/html")
    return email.send(fail_silently=fail_silently)


def send_verification_email(user: User, request: HttpRequest) -> None:
    purpose = AccountToken.PURPOSE_EMAIL_VERIFY
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        email = EmailAddress.objects.filter(user=user).first()
        if email is None or email.verified_at is not None:
            return
        active = AccountToken.objects.filter(user=user, purpose=purpose, used_at__isnull=True)
        previous = list(active.values_list("pk", flat=True))
        raw = issue_token(
            user, purpose, ttl_seconds=settings.EMAIL_VERIFICATION_TIMEOUT, email=email.email
        )

    # SMTP must not hold a database lock. Retire only tokens that predate this
    # attempt, and only after the backend accepts the replacement.
    try:
        _deliver_verification(email.email, raw, request)
    except Exception:
        with transaction.atomic():
            consume_token(raw, purpose)
        raise
    active.filter(pk__in=previous).update(used_at=timezone.now())


def _deliver_verification(recipient: str, raw: str, request: HttpRequest) -> None:
    with override(getattr(request, "LANGUAGE_CODE", "en")):
        path = reverse("accounts:verify_email", args=[raw])
        url = settings.PORTAL_ORIGIN.rstrip("/") + path
        subject = pgettext("account", "Confirm your {portal} email").format(
            portal=settings.PORTAL_NAME
        )
        body = pgettext("account", "Confirm your email: {url}").format(url=url)
        sent = _send_account_message(
            recipient=recipient,
            subject=subject,
            body=body,
            template="confirm_email",
            action_url=url,
        )
    if sent != 1:
        raise RuntimeError("Mail backend did not accept the message")


def verify_email_token(raw: str) -> EmailAddress | None:
    # ARCADE-EMAIL-VERIFY-RESET-RACE-001: take the same User row lock as
    # ``_update_email``/``password_reset_confirm`` before consuming the token
    # or touching EmailAddress. A concurrent email change then linearizes:
    # the link is only honoured while the address it was issued for is still
    # current, so a change cannot leave the new address marked as verified.
    pending = find_token(raw, AccountToken.PURPOSE_EMAIL_VERIFY)
    if pending is None:
        return None
    user = User.objects.select_for_update().filter(pk=pending.user_id).first()
    if user is None:
        return None
    token = consume_token(raw, AccountToken.PURPOSE_EMAIL_VERIFY)
    if token is None or token.user_id != user.pk:
        return None
    email = EmailAddress.objects.filter(user_id=user.pk).first()
    if email is None or email.email.casefold() != token.email.casefold():
        return None
    if email.verified_at is None:
        email.verified_at = timezone.now()
        email.save(update_fields=["verified_at", "updated_at"])
    return email


@dataclass(frozen=True)
class PasswordResetDelivery:
    """Token data snapshotted under the User lock for post-commit delivery."""

    recipient: str
    raw_token: str


def prepare_password_reset_email(
    user: User,
    email: EmailAddress,
) -> PasswordResetDelivery:
    """Invalidate old tokens and issue a reset token while the caller holds the lock.

    This function deliberately performs no I/O outside the database. The
    caller must invoke it inside the transaction that holds the User row lock,
    then pass the returned immutable snapshot to
    :func:`send_password_reset_email` only after that transaction commits.
    """
    invalidate_tokens(user, AccountToken.PURPOSE_PASSWORD_RESET)
    raw = issue_token(
        user,
        AccountToken.PURPOSE_PASSWORD_RESET,
        ttl_seconds=settings.PASSWORD_RESET_TIMEOUT,
        email=email.email,
    )
    return PasswordResetDelivery(recipient=email.email, raw_token=raw)


def send_password_reset_email(delivery: PasswordResetDelivery, request: HttpRequest) -> None:
    """Deliver an already-created reset token; never touches the User lock."""
    with override(getattr(request, "LANGUAGE_CODE", "en")):
        path = reverse("accounts:password_reset_confirm", args=[delivery.raw_token])
        url = settings.PORTAL_ORIGIN.rstrip("/") + path
        subject = pgettext("account", "Reset your {portal} password").format(
            portal=settings.PORTAL_NAME
        )
        body = pgettext("account", "Reset your password: {url}").format(url=url)
        sent = _send_account_message(
            recipient=delivery.recipient,
            subject=subject,
            body=body,
            template="password_reset",
            action_url=url,
        )
    if sent != 1:
        raise RuntimeError("Mail backend did not accept the message")


def send_2fa_change_notice(user: User, *, enabled: bool) -> None:
    email = EmailAddress.objects.filter(user=user, verified_at__isnull=False).first()
    if email is None:
        return
    if enabled:
        subject = pgettext("account", "Two-factor authentication enabled on {portal}")
    else:
        subject = pgettext("account", "Two-factor authentication disabled on {portal}")
    _send_account_message(
        recipient=email.email,
        subject=subject.format(portal=settings.PORTAL_NAME),
        body=pgettext("account", "If you did not make this change, contact support immediately."),
        template="security_alert",
        fail_silently=True,
    )


def send_email_change_notice(old_email: str, request: HttpRequest) -> None:
    """Notify the previous (verified) address after a committed change.

    The caller snapshots the old address while holding the account row lock
    and invokes this after the transaction commits, so no mail is sent while
    the lock is held.
    """
    with override(getattr(request, "LANGUAGE_CODE", "en")):
        subject = pgettext("account", "Your {portal} email was changed").format(
            portal=settings.PORTAL_NAME
        )
        body = pgettext(
            "account", "A new email was added to your account. If it was not you, contact support."
        )
        _send_account_message(
            recipient=old_email,
            subject=subject,
            body=body,
            template="security_alert",
            fail_silently=True,
        )


def find_verified_email(value: str) -> EmailAddress | None:
    return EmailAddress.objects.filter(
        email__iexact=value.strip(),
        verified_at__isnull=False,
    ).first()


def password_reset_token_valid(raw: str) -> bool:
    token = find_token(raw, AccountToken.PURPOSE_PASSWORD_RESET)
    return token is not None and token.user.is_active


def password_reset_token_user(raw: str) -> User | None:
    token = find_token(raw, AccountToken.PURPOSE_PASSWORD_RESET)
    if token is None or not token.user.is_active:
        return None
    return token.user
