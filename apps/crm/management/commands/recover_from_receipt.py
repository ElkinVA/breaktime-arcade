"""Recover into a new database without connecting to the lost application DB."""

import json
import os
import re
import stat
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.crm.services import backup
from apps.crm.services.backup_crypto import (
    FORMAT_VERSION,
    BackupCryptoError,
    configured_key_id,
    decrypt_file,
    resolve_passphrase,
    sha256_file,
)
from apps.crm.services.backup_remote import BackupRemoteError, S3BackupTarget, valid_version_id

MAX_RECEIPT_BYTES = 16384
FIELDS = {
    "run_id",
    "finished_at",
    "bucket",
    "key",
    "size_bytes",
    "sha256",
    "plaintext_sha256",
    "key_id",
    "format_version",
}


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _receipt(path: Path, target: S3BackupTarget) -> dict[str, Any]:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError
        raw = stream.read(MAX_RECEIPT_BYTES + 1)
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ValueError
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(data, dict) or set(data) not in (FIELDS, FIELDS | {"version_id"}):
        raise ValueError
    if not all(isinstance(data[k], str) for k in FIELDS - {"size_bytes", "format_version"}):
        raise ValueError
    if "version_id" in data and not valid_version_id(data["version_id"]):
        raise ValueError
    prefix = f"{target.prefix}/" if target.prefix else ""
    run_id = UUID(data["run_id"])
    if not (
        str(run_id) == data["run_id"]
        and datetime.fromisoformat(data["finished_at"]).tzinfo is not None
        and data["bucket"] == target.bucket
        and re.fullmatch(
            re.escape(prefix) + rf"ba-[0-9]{{8}}T[0-9]{{6}}Z-{run_id}\.dump\.enc", data["key"]
        )
        and type(data["size_bytes"]) is int
        and data["size_bytes"] > 0
        and type(data["format_version"]) is int
        and data["format_version"] == FORMAT_VERSION
        and data["key_id"] == configured_key_id()
        and all(re.fullmatch("[a-f0-9]{64}", data[k]) for k in ("sha256", "plaintext_sha256"))
    ):
        raise ValueError
    return data


class Command(BaseCommand):
    help = "Восстановить новую БД по независимой квитанции без исходного журнала"
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("receipt", type=Path)
        parser.add_argument("--target-db", required=True)
        parser.add_argument("--version-id", help="Версия объекта из независимого журнала")

    def handle(self, *args: Any, **options: Any) -> None:
        name = options["target_db"]
        stage = "проверка цели и квитанции"
        try:
            backup._assert_safe_target(name)
            target = S3BackupTarget.from_settings()
            receipt = _receipt(options["receipt"], target)
            version = receipt.get("version_id")
            if options["version_id"] is not None:
                if not valid_version_id(options["version_id"]) or (
                    version is not None and version != options["version_id"]
                ):
                    raise ValueError
                version = options["version_id"]
            stage = "чтение ключа"
            secret = resolve_passphrase(required=True)
            if not secret:
                raise ValueError
            with tempfile.TemporaryDirectory(prefix=".ba-recovery-") as directory:
                encrypted = Path(directory) / "backup.enc"
                archive = Path(directory) / "backup.dump"
                stage = "загрузка и проверка зашифрованного файла"
                target.download(
                    receipt["key"],
                    encrypted,
                    expected_size=receipt["size_bytes"],
                    expected_sha256=receipt["sha256"],
                    version_id=version,
                )
                stage = "расшифровка и проверка архива"
                decrypt_file(encrypted, archive, secret, expected_key_id=receipt["key_id"])
                if sha256_file(archive) != receipt["plaintext_sha256"]:
                    raise ValueError
                backup._validate_restore_archive(archive)
                stage = "создание новой БД, восстановление и проверка таблиц"
                tables, required, migrations = backup._create_and_restore(
                    name, archive, backup._db_params(), backup._pg_env()
                )
        except (
            OSError,
            ValueError,
            RecursionError,
            BackupCryptoError,
            BackupRemoteError,
            backup.RestoreCheckError,
            subprocess.SubprocessError,
        ):
            # Neither provider errors nor pg_restore stderr belong in operator logs.
            raise CommandError(f"Восстановление остановлено. Этап — {stage}.") from None
        self.stdout.write(
            f"OK target={name} tables={tables} required={required} migrations={migrations}"
        )
