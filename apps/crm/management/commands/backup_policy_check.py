"""One-off bucket audit using separate read-only credentials."""

from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.services.backup_policy import DEFAULT_RETENTION_DAYS
from apps.crm.services.backup_remote import S3BackupTarget


class Command(BaseCommand):
    help = "Проверить версионирование, срок защиты и шифрование S3 без записи объектов."
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--minimum-days", type=int, default=DEFAULT_RETENTION_DAYS)

    def handle(self, *args: Any, **options: Any) -> None:
        days = options["minimum_days"]
        if type(days) is not int or days < 1:
            raise CommandError("--minimum-days должен быть положительным целым числом")
        if not all(
            str(getattr(settings, key, "") or "").strip()
            for key in ("BACKUP_TARGET_URI", "S3_ACCESS_KEY", "S3_SECRET_KEY")
        ):
            raise CommandError("Задайте BACKUP_TARGET_URI, S3_ACCESS_KEY и S3_SECRET_KEY")
        try:
            endpoint = urlsplit(settings.S3_ENDPOINT)
            if endpoint.scheme != "https" or not endpoint.hostname:
                raise CommandError("Укажите явный HTTPS-адрес S3_ENDPOINT")
            results = S3BackupTarget.from_settings().inspect_policy(days)
        except CommandError:
            raise
        except Exception:
            raise CommandError("Не удалось настроить клиент S3 для проверки") from None
        self.stdout.write(f"minimum_days={days}")
        for label, status in results.items():
            self.stdout.write(f"{label}={status}")
        if any(status != "ok" for status in results.values()):
            raise CommandError("Настройки защиты резервных копий не подтверждены")
