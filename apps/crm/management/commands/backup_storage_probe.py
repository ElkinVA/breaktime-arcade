"""One-off storage compatibility check using only synthetic bytes."""

from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.services.backup_remote import S3BackupTarget


class Command(BaseCommand):
    help = "Записать случайный маркер 64 байта в probes/ и проверить защиту записи и скачивание."
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--confirm-bucket", required=True, help="Имя проверяемого бакета")

    def handle(self, *args: Any, **options: Any) -> None:
        if not all(
            str(getattr(settings, key, "") or "").strip()
            for key in ("BACKUP_TARGET_URI", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_ENDPOINT")
        ):
            raise CommandError("Явно задайте адрес хранилища, бакет и оба ключа доступа")
        try:
            endpoint = urlsplit(settings.S3_ENDPOINT)
            if endpoint.scheme != "https" or not endpoint.hostname:
                raise CommandError("Для проверки требуется HTTPS")
            target = S3BackupTarget.from_settings()
            if target.bucket != options["confirm_bucket"]:
                raise CommandError("Имя бакета не совпадает с BACKUP_TARGET_URI")
            target.probe_storage()
        except CommandError:
            raise
        except Exception:
            raise CommandError(
                "Не подтверждены условная запись и чтение версии по SHA-256"
            ) from None
        self.stdout.write("conditional_put=ok version_download=ok sha256=ok")
