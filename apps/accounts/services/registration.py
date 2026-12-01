"""Создание аккаунта и профиля в одной транзакции."""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.accounts.models import (
    EmailAddress,
    NicknameHistory,
    User,
    UserLegalAcceptance,
    UserProfile,
)
from apps.accounts.services.nickname import nickname_skeleton, normalize_nickname
from apps.content.services.legal import resolve_registration_versions
from apps.i18n.models import Language

logger = logging.getLogger(__name__)

STALE_REGISTRATION_FORM_MESSAGE = (
    "Страница регистрации устарела: условия изменились. "
    "Обновите страницу, ознакомьтесь с актуальными документами и отправьте форму ещё раз."
)


class RegistrationStaleFormError(ValidationError):
    """The submitted form was rendered for a different legal version."""

    def __init__(self) -> None:
        super().__init__(STALE_REGISTRATION_FORM_MESSAGE)

    def __str__(self) -> str:
        return STALE_REGISTRATION_FORM_MESSAGE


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
    shown_terms_version: str,
    shown_privacy_version: str,
    marketing_consent: bool = False,
    ip: str | None = None,
) -> User:
    if not age_confirmed:
        raise ValidationError("Требуется подтверждение возраста 16+.")
    if not terms_accepted or not privacy_accepted:
        raise ValidationError("Требуется принять условия и политику.")

    # Lock both document rows before resolving. The lock is held through the
    # acceptance write, so a concurrent publication cannot move the user to a
    # version that was not shown when the form was rendered.
    legal_versions = resolve_registration_versions(for_update=True)
    shown_terms = str(shown_terms_version or "").strip()
    shown_privacy = str(shown_privacy_version or "").strip()
    if (
        not shown_terms
        or not shown_privacy
        or shown_terms != legal_versions.terms_version
        or shown_privacy != legal_versions.privacy_version
    ):
        logger.warning("accounts.registration.stale_form")
        raise RegistrationStaleFormError()

    normalized = normalize_nickname(nickname)
    skeleton = nickname_skeleton(normalized)
    login = login.strip().lower()
    email = email.strip().lower()

    if UserProfile.objects.filter(nickname_skeleton=skeleton).exists():
        raise ValidationError("Этот никнейм уже занят.")
    if email and EmailAddress.objects.filter(email__iexact=email).exists():
        raise ValidationError("Этот email уже используется.")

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
        terms_version=legal_versions.terms_version,
        privacy_version=legal_versions.privacy_version,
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
