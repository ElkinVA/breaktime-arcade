"""Daily transfer from an immutable snapshot, due-date check and clean recovery."""

import tarfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.services.asset_snapshot import SnapshotError, create_snapshot
from apps.crm.services.asset_transfer import AssetTransfer, due_day
from apps.crm.services.backup_crypto import BackupCryptoError
from apps.crm.services.backup_remote import BackupRemoteError


class Command(BaseCommand):
    help = "Передача, проверка и восстановление версий игровых файлов."
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("journal", type=Path)
        commands = parser.add_subparsers(dest="action", required=True)
        daily = commands.add_parser("daily")
        daily.add_argument("spool", type=Path)
        send = commands.add_parser("send")
        send.add_argument("source", type=Path)
        send.add_argument("day", type=date.fromisoformat)
        commands.add_parser("check")
        restore = commands.add_parser("restore")
        restore.add_argument("day", type=date.fromisoformat)
        restore.add_argument("output", type=Path)

    def handle(self, *args: Any, **options: Any) -> None:
        journal = options["journal"]
        action = options["action"]
        now = datetime.now(UTC)
        try:
            target = AssetTransfer.from_settings()
            if action == "daily":
                day = now.date()
                source = options["spool"] / day.isoformat()
                if not source.exists() and not (journal / f"{day}.json").exists():
                    create_snapshot(source)
                if source.exists():
                    count = target.send(source, journal, day)
                else:
                    count = target.recover(journal, day)
            elif action == "send":
                day = options["day"]
                count = target.send(options["source"], journal, day)
            elif action == "check":
                day = due_day(now)
                count = target.recover(journal, day)
            else:
                day = options["day"]
                count = target.recover(journal, day, options["output"])
        except (
            SnapshotError,
            BackupRemoteError,
            BackupCryptoError,
            OSError,
            ValueError,
            tarfile.TarError,
            EOFError,
        ) as exc:
            raise CommandError(
                f"asset_transfer_failed action={action} error={type(exc).__name__}"
            ) from None
        self.stdout.write(f"asset_transfer_ok action={action} day={day} files={count}")
