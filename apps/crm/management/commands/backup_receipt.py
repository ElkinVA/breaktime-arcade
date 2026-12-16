"""Export a narrow recovery record from a trusted journal before a disaster."""

import json
import re
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.models.backup import BackupRun
from apps.crm.services.backup_crypto import FORMAT_VERSION, KEY_ID_PATTERN
from apps.crm.services.backup_remote import BackupRemoteError, parse_s3_uri, valid_version_id


class Command(BaseCommand):
    help = "Выгрузить JSON для независимой сверки зашифрованного объекта S3."
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("run_id", type=UUID)

    def handle(self, *args: Any, **options: Any) -> None:
        run = BackupRun.objects.filter(
            pk=options["run_id"], type=BackupRun.TYPE_FULL, status=BackupRun.STATUS_SUCCESS
        ).first()
        if run is None or run.finished_at is None:
            raise CommandError("Успешный полный бэкап не найден")
        try:
            bucket, prefix = parse_s3_uri(settings.BACKUP_TARGET_URI or "")
        except BackupRemoteError:
            raise CommandError("Проверьте настройки хранилища") from None
        meta = run.meta if isinstance(run.meta, dict) else {}
        remote = meta.get("remote")
        plain = meta.get("plaintext_sha256")
        kid = meta.get("key_id")
        key = remote.get("key") if isinstance(remote, dict) else None
        folder = f"{prefix}/" if prefix else ""
        if not (
            isinstance(remote, dict)
            and isinstance(key, str)
            and re.fullmatch(
                re.escape(folder) + rf"ba-[0-9]{{8}}T[0-9]{{6}}Z-{run.id}\.dump\.enc", key
            )
            and remote.get("bucket") == bucket
            and remote.get("uri") == run.remote_uri == f"s3://{bucket}/{key}"
            and ("version_id" not in remote or valid_version_id(remote["version_id"]))
            and remote.get("checksum_verified") is True
            and type(remote.get("size_bytes")) is int
            and run.size_bytes is not None
            and remote.get("size_bytes") == run.size_bytes > 0
            and remote.get("sha256") == run.sha256
            and re.fullmatch("[0-9a-f]{64}", run.sha256)
            and meta.get("encrypted") is True
            and type(meta.get("format_version")) is int
            and meta.get("format_version") == FORMAT_VERSION
            and isinstance(kid, str)
            and KEY_ID_PATTERN.fullmatch(kid)
            and isinstance(plain, str)
            and re.fullmatch("[0-9a-f]{64}", plain)
        ):
            raise CommandError("Не подтверждены метаданные зашифрованного объекта")
        self.stdout.write(
            json.dumps(
                {
                    "run_id": str(run.id),
                    "finished_at": run.finished_at.isoformat(),
                    "bucket": bucket,
                    "key": key,
                    **({"version_id": remote["version_id"]} if "version_id" in remote else {}),
                    "size_bytes": run.size_bytes,
                    "sha256": run.sha256,
                    "plaintext_sha256": plain,
                    "key_id": kid,
                    "format_version": FORMAT_VERSION,
                },
                sort_keys=True,
            )
        )
