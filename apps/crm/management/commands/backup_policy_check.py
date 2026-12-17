"""One-off bucket audit using separate read-only credentials."""

import os
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.services.backup_policy import DEFAULT_RETENTION_DAYS
from apps.crm.services.backup_remote import S3BackupTarget
from apps.crm.services.backup_yandex import inspect_yandex_bucket


class Command(BaseCommand):
    help = "Проверить версионирование, срок защиты и шифрование S3 без записи объектов."
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--minimum-days", type=int, default=DEFAULT_RETENTION_DAYS)
        parser.add_argument(
            "--yandex-cloud",
            action="store_true",
            help="Проверить настройки бакета через профиль yc на рабочей машине оператора.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        days = options["minimum_days"]
        if type(days) is not int or days < 1:
            raise CommandError("--minimum-days должен быть положительным целым числом")
        if options["yandex_cloud"]:
            self.stdout.write("source=yandex-cloud")
            results = self._yandex_results(days)
        else:
            results = self._s3_results(days)
        self.stdout.write(f"minimum_days={days}")
        for label, status in results.items():
            self.stdout.write(f"{label}={status}")
        if any(status != "ok" for status in results.values()):
            raise CommandError("Настройки защиты резервных копий не подтверждены")

    @staticmethod
    def _yandex_results(days: int) -> dict[str, str]:
        if (
            settings.S3_ENDPOINT != "https://storage.yandexcloud.net"
            or settings.S3_REGION != "ru-central1"
        ):
            raise CommandError("Проверьте S3_ENDPOINT и S3_REGION для Yandex Object Storage")
        folder_id = os.environ.get("BACKUP_YC_FOLDER_ID", "")
        key_id = os.environ.get("BACKUP_YC_KMS_KEY_ID", "")
        if not folder_id or not key_id:
            raise CommandError("Задайте BACKUP_YC_FOLDER_ID и BACKUP_YC_KMS_KEY_ID")
        try:
            return inspect_yandex_bucket(
                S3BackupTarget.from_settings().bucket,
                folder_id=folder_id,
                key_id=key_id,
                minimum_days=days,
            )
        except Exception:
            # The CLI error and the response may contain private identifiers or credentials.
            raise CommandError("Проверка через yc не выполнена. Проверьте профиль и цель") from None

    @staticmethod
    def _s3_results(days: int) -> dict[str, str]:
        if not all(
            str(getattr(settings, key, "") or "").strip()
            for key in ("BACKUP_TARGET_URI", "S3_ACCESS_KEY", "S3_SECRET_KEY")
        ):
            raise CommandError("Задайте BACKUP_TARGET_URI, S3_ACCESS_KEY и S3_SECRET_KEY")
        try:
            endpoint = urlsplit(settings.S3_ENDPOINT)
            if endpoint.scheme != "https" or not endpoint.hostname:
                raise CommandError("Укажите явный HTTPS-адрес S3_ENDPOINT")
            return S3BackupTarget.from_settings().inspect_policy(days)
        except CommandError:
            raise
        except Exception:
            raise CommandError("Не удалось настроить клиент S3 для проверки") from None
