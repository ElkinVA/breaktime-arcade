"""Inspect launch mail settings and published contacts without sending mail."""

from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import DomainNameValidator

from apps.core.branding import public_mailbox, public_support_email
from apps.i18n.models import Language, TranslationEntry
from apps.i18n.services.dictionary import cached_dictionaries


def smtp_issues() -> list[str]:
    issues = []
    if settings.EMAIL_BACKEND != "django.core.mail.backends.smtp.EmailBackend":
        issues.append("EMAIL_BACKEND")
    host = settings.EMAIL_HOST.strip().lower()
    try:
        DomainNameValidator()(host)
    except ValidationError:
        issues.append("EMAIL_HOST")
    else:
        if (
            host != settings.EMAIL_HOST.lower()
            or host.split(".")[0] in {"mailpit", "mailhog"}
            or not public_mailbox(f"probe@{host}")
        ):
            issues.append("EMAIL_HOST")
    # Postbox supports STARTTLS on 587. Its other port (465) uses implicit TLS.
    postbox = host.removesuffix(".") == "postbox.cloud.yandex.net"
    port = settings.EMAIL_PORT
    if type(port) is not int or not 1 <= port <= 65535 or (postbox and port != 587):
        issues.append("EMAIL_PORT")
    if not settings.EMAIL_USE_TLS or settings.EMAIL_USE_SSL:
        issues.append("STARTTLS")
    username = settings.EMAIL_HOST_USER
    password = settings.EMAIL_HOST_PASSWORD
    if (postbox or username or password) and not (
        username and password and username.strip() and password.strip()
    ):
        issues.append("EMAIL_USER/EMAIL_PASSWORD")
    sender = settings.DEFAULT_FROM_EMAIL
    if not public_mailbox(sender) or sender != sender.strip():
        issues.append("DEFAULT_FROM_EMAIL")
    return issues


def contact_issues(languages: list[Language]) -> list[str]:
    # The dictionary uses case-sensitive Python keys even on a citext database.
    contacts = {
        code: value
        for code, namespace, key, value in TranslationEntry.objects.filter(
            language__in=languages,
            namespace="footer",
            key="email",
            status=TranslationEntry.STATUS_PUBLISHED,
        ).values_list("language__code", "namespace", "key", "value")
        if namespace == "footer" and key == "email" and value.strip()
    }
    # Read existing dictionaries without warming or invalidating them. A cached
    # dictionary missing the key uses English, even if the DB now has a value.
    codes = [row.code for row in languages]
    current = contacts.copy()
    for code, dictionary in cached_dictionaries(codes).items():
        current.pop(code, None)
        footer = dictionary.get("footer", {})
        if "email" in footer:
            current[code] = footer["email"]

    missing, stale = [], []
    for code in codes:
        expected = public_support_email(contacts.get(code, contacts.get("en", "")))
        displayed = public_support_email(current.get(code, current.get("en", "")))
        if not expected:
            missing.append(code)
        if expected != displayed:
            stale.append(code)
    issues = []
    if missing:
        issues.append("support missing for " + ", ".join(missing))
    if stale:
        issues.append("support cache mismatch for " + ", ".join(stale))
    return issues


class Command(BaseCommand):
    help = "Check SMTP settings and footer contacts without sending messages or printing addresses."

    def handle(self, *args: Any, **options: Any) -> None:
        issues = smtp_issues()
        languages = list(Language.objects.filter(is_active=True).order_by("code"))
        if not any(row.code == "en" for row in languages):
            issues.append("active English fallback")
        if not settings.SUPPORT_EMAIL:
            issues.extend(contact_issues(languages))
        elif not public_support_email(""):
            issues.append("support missing for all languages")
        if issues:
            raise CommandError("Mail configuration incomplete. Check " + ". ".join(issues))
        self.stdout.write(
            f"OK mail configuration, active languages={len(languages)}, delivery untested"
        )
