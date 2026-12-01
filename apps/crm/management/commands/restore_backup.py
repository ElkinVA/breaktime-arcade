from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.crm.services.backup import run_restore


class Command(BaseCommand):
    help = "Восстановить локальный/удалённый бэкап в явно указанную новую БД"

    def add_arguments(self, parser):
        parser.add_argument("--file", default=None, help="Локальный .dump/.dump.enc")
        parser.add_argument(
            "--remote-key", default=None, help="Key зашифрованного объекта в backup target"
        )
        parser.add_argument(
            "--target-db",
            required=True,
            help="Новая/пустая БД; рабочая БД и postgres/template запрещены",
        )
        parser.add_argument(
            "--drop-target",
            action="store_true",
            help="Удалить target DB после успешной проверки",
        )

    def handle(self, *args, **opts):
        path = Path(opts["file"]) if opts["file"] else None
        if path is not None and opts["remote_key"]:
            raise CommandError("Укажите либо --file, либо --remote-key")
        run = run_restore(
            path,
            target_db=str(opts["target_db"]),
            remote_key=opts["remote_key"],
            drop_after=bool(opts["drop_target"]),
        )
        if run.status == "success":
            self.stdout.write(
                self.style.SUCCESS(
                    f"OK run={run.id} target={opts['target_db']} verified_at={run.verified_at}"
                )
            )
            return
        raise CommandError(f"Restore failed: {run.error_message}")
