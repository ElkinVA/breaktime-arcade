"""Offline creation and recovery, with no access to external storage."""

import tarfile
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.services.asset_snapshot import SnapshotError, create_snapshot, restore_snapshot
from apps.crm.services.backup_crypto import BackupCryptoError


class Command(BaseCommand):
    help = "Снимок игровых файлов из неизменяемого источника или восстановление в новый каталог."
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        commands = parser.add_subparsers(dest="action", required=True)
        create = commands.add_parser("create")
        create.add_argument("output", type=Path)
        restore = commands.add_parser("restore")
        restore.add_argument("archive", type=Path)
        restore.add_argument("receipt", type=Path)
        restore.add_argument("output", type=Path)

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            if options["action"] == "create":
                count = create_snapshot(options["output"])
            else:
                count = restore_snapshot(options["archive"], options["receipt"], options["output"])
        except (
            SnapshotError,
            BackupCryptoError,
            OSError,
            ValueError,
            tarfile.TarError,
            EOFError,
        ) as exc:
            raise CommandError(f"Снимок не подтверждён ({type(exc).__name__})") from None
        self.stdout.write(f"files={count}")
