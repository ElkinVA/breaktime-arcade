"""Создание аккаунта и профиля в одной транзакции."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import pgettext

from apps.accounts.models import (
    EmailAddress,
    NicknameHistory,
    User,
    UserLegalAcceptance,
    UserProfile,
)
from apps.accounts.services.nickname import nickname_skeleton, normalize_nickname
from apps.content.services.legal import (
    InvalidRegistrationSnapshot,
    resolve_registration_versions,
    verify_registration_snapshot,
)
from apps.core.legal import LEGAL_DOCUMENTS, legal_version, uses_legal_crm
from apps.i18n.models import Language

MAX_LEGAL_VERSION_LENGTH = 64


class RegistrationStaleFormError(ValidationError):
    """Consent must be requested again for the newly published version."""


def _ip_hash(ip: str | None) -> str:
    if not ip:
        return ""
    return hashlib.sha256(ip.encode()).hexdigest()


@transaction.atomic
def register_user(
    *,
    login: str,
    password: str,
    nickname: str,
    email: str = "",
    language_code: str = "en",
    age_confirmed: bool,
    terms_accepted: bool,
    privacy_accepted: bool,
    marketing_consent: bool = False,
    ip: str | None = None,
    legal_snapshot: str = "",
) -> User:
    if not age_confirmed:
        raise ValidationError("Требуется подтверждение возраста 16+.")
    if not terms_accepted or not privacy_accepted:
        raise ValidationError("Требуется принять условия и политику.")

    # Use the same normalized value that the legal page displays, so a value
    # with surrounding whitespace cannot be displayed as "v1" but stored as
    # " v1 ". Overlong labels fail as a form error, not a database DataError.
    terms_version = legal_version(LEGAL_DOCUMENTS["terms"])
    privacy_version = legal_version(LEGAL_DOCUMENTS["privacy"])
    if (
        len(terms_version) > MAX_LEGAL_VERSION_LENGTH
        or len(privacy_version) > MAX_LEGAL_VERSION_LENGTH
    ):
        raise ValidationError(pgettext("account", "The document version is too long."))

    if uses_legal_crm():
        try:
            snapshot = verify_registration_snapshot(legal_snapshot)
        except InvalidRegistrationSnapshot as exc:
            raise RegistrationStaleFormError(
                pgettext("account", "Review the updated documents and confirm your consent again.")
            ) from exc
        live = resolve_registration_versions(for_update=True)
        if not snapshot.matches(live):
            raise RegistrationStaleFormError(
                pgettext("account", "Review the updated documents and confirm your consent again.")
            )
        terms_version, privacy_version = live.terms_version, live.privacy_version

    normalized = normalize_nickname(nickname)
    skeleton = nickname_skeleton(normalized)
    login = login.strip().lower()
    email = email.strip().lower()

    if UserProfile.objects.filter(nickname_skeleton=skeleton).exists():
        raise ValidationError(pgettext("account", "This nickname is taken."))
    if email and EmailAddress.objects.filter(email__iexact=email).exists():
        raise ValidationError(pgettext("account", "This email address is already in use."))

    user = User.objects.create_user(login=login, password=password)
    language = Language.objects.filter(code=language_code, is_active=True).first()
    now = datetime.now(UTC)
    UserProfile.objects.create(
        user=user,
        nickname=normalized,
        nickname_skeleton=skeleton,
        language=language,
        age_confirmed_at=now if age_confirmed else None,
        marketing_consent_at=now if marketing_consent else None,
    )
    NicknameHistory.objects.create(
        user=user,
        nickname=normalized,
        nickname_skeleton=skeleton,
    )
    if email:
        EmailAddress.objects.create(user=user, email=email)
    UserLegalAcceptance.objects.create(
        user=user,
        terms_version=terms_version,
        privacy_version=privacy_version,
        ip_hash=_ip_hash(ip),
    )
    return user


def ensure_profile(user: User) -> UserProfile:
    """Для служебных/старых пользователей, созданных до профиля."""
    profile = UserProfile.objects.filter(user=user).first()
    if profile is not None:
        return profile
    nickname = (user.login or "player")[:20]
    while len(nickname) < 3:
        nickname += "0"
    base = nickname
    index = 1
    while True:
        candidate = nickname if index == 1 else f"{base[:17]}{index:02d}"[:20]
        skeleton = nickname_skeleton(candidate)
        if not UserProfile.objects.filter(nickname_skeleton=skeleton).exists():
            break
        index += 1
    return UserProfile.objects.create(
        user=user,
        nickname=candidate,
        nickname_skeleton=skeleton,
    )
