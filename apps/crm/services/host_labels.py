"""Owner changes to the additional game host reservations."""

from __future__ import annotations

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.models import Q

from apps.accounts.models import User
from apps.catalog.models import Game
from apps.crm.models import AdminAuditLog
from apps.crm.services.audit import record_audit
from apps.pipeline.services.host_labels import lock_game_id, system_hosts
from apps.theme.models import SiteSettings


@transaction.atomic
def change_reservation(*, actor: User, label: str, operation: str, ip: str | None) -> None:
    label = label.strip().lower()
    if operation not in {"add", "remove"}:
        raise ValidationError("Выберите действие.")
    if label in system_hosts():
        raise ValidationError("Служебное имя нельзя изменить.")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label):
        raise ValidationError(
            "Укажите одно имя без домена, используя латинские буквы, цифры и дефис."
        )

    # Serialize creation of the first settings row, then block concurrent
    # imports of this label until the reservation and audit have committed.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('crm.game_hosts'), 1)")
    technical_id = label.replace("-", "_")
    lock_game_id(technical_id)
    rows = list(SiteSettings.objects.select_for_update().order_by("pk"))
    if any(
        not isinstance(row.reserved_host_labels, list)
        or not all(isinstance(item, str) for item in row.reserved_host_labels)
        for row in rows
    ):
        raise ValidationError("Проверьте формат списка зарезервированных имён в настройках сайта.")
    matches = [
        row
        for row in rows
        if any(item.strip().lower() == label for item in row.reserved_host_labels)
    ]
    if operation == "add":
        if matches:
            raise ValidationError("Имя уже зарезервировано.")
        if Game.objects.filter(
            Q(technical_id=technical_id)
            | Q(host_label__iexact=label)
            | Q(host_label__iexact=f"{label}.{settings.GAMES_DOMAIN}")
        ).exists():
            raise ValidationError("Имя уже принадлежит игре.")
        targets = rows[:1] or [SiteSettings()]
    else:
        if not matches:
            raise ValidationError("Имя отсутствует в дополнительном списке.")
        targets = matches
    for row in targets:
        labels = [item for item in row.reserved_host_labels if item.strip().lower() != label]
        if operation == "add":
            labels.append(label)
        row.reserved_host_labels = labels
        row.save()
        record_audit(
            actor=actor,
            action=AdminAuditLog.ACTION_GAME_HOST_RESERVED_CHANGED,
            object_type="site_settings",
            object_id=row.pk,
            before={"host_label": label, "reserved": operation == "remove"},
            after={"host_label": label, "reserved": operation == "add"},
            ip=ip,
        )
