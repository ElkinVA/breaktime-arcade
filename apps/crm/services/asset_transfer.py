"""One sealed snapshot per UTC day. The receipt lives on an independent mount."""

from __future__ import annotations

import json
import os
import re
import stat
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from .asset_snapshot import ARCHIVE, RECEIPT, SnapshotError, restore_snapshot
from .backup_crypto import sha256_file
from .backup_remote import MAX_SINGLE_PUT_BYTES, BackupRemoteError, S3BackupTarget


def due_day(now: datetime) -> date:
    """A snapshot is due by 06:00 UTC, including on month/year boundaries."""
    return (now.astimezone(UTC) - timedelta(hours=6)).date()


def _read(path: Path, day: date) -> dict[str, Any]:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
        raise SnapshotError("Неверный файл квитанции")
    record = json.loads(path.read_bytes())
    if not isinstance(record, dict) or not isinstance(record.get("created_at"), str):
        raise SnapshotError("Нет времени создания снимка")
    created = datetime.fromisoformat(record["created_at"])
    if (
        created.tzinfo is None
        or created.astimezone(UTC).date() != day
        or created > datetime.now(UTC)
        or type(record.get("size")) is not int
        or not 0 < record["size"] <= MAX_SINGLE_PUT_BYTES
        or not isinstance(record.get("sha256"), str)
        or not re.fullmatch("[0-9a-f]{64}", record["sha256"])
    ):
        raise SnapshotError("Неверные дата, размер или хеш снимка")
    return record


def _publish(receipt: Path, record: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(dir=receipt.parent) as tmp:
        tmp.write(json.dumps(record, sort_keys=True).encode() + b"\n")
        tmp.flush()
        os.fsync(tmp.fileno())
        # No replace, including when two workers finish simultaneously.
        os.link(tmp.name, receipt)
    fd = os.open(receipt.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class AssetTransfer(S3BackupTarget):
    """Only acknowledge a locked version after recovering its actual bytes."""

    def _journal(self, journal: Path) -> int:
        marker = journal / ".skipster-assets"
        info = marker.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size > 2048
            or marker.read_text().strip() != self.uri
            or info.st_dev != journal.stat().st_dev
        ):
            raise SnapshotError("Неверный журнал копий")
        return info.st_dev

    def _object_key(self, day: date) -> str:
        return "/".join(filter(None, [self.prefix, "assets", day.isoformat(), ARCHIVE]))

    def _version(self, key: str) -> str | None:
        try:
            listing = self._get_client().list_object_versions(Bucket=self.bucket, Prefix=key)
        except Exception:
            raise BackupRemoteError("Нет подтверждения списка версий") from None
        versions = [v["VersionId"] for v in listing.get("Versions", []) if v["Key"] == key]
        if listing.get("IsTruncated") is not False or len(versions) > 1:
            raise BackupRemoteError("Список версий неполный или неоднозначный")
        if not versions and any(v["Key"] == key for v in listing.get("DeleteMarkers", [])):
            raise BackupRemoteError("Сохранилась только метка удаления")
        if versions and (
            not isinstance(versions[0], str) or not versions[0].strip() or versions[0] == "null"
        ):
            raise BackupRemoteError("Нет идентификатора версии")
        return versions[0] if versions else None

    def _locked(self, key: str, version: str) -> None:
        args = {"Bucket": self.bucket, "Key": key, "VersionId": version}
        try:
            client = self._get_client()
            meta = client.head_object(**args)
            lock = client.get_object_retention(**args)["Retention"]
            valid = (
                meta["VersionId"] == version
                and lock["Mode"] == "COMPLIANCE"
                and lock["RetainUntilDate"] >= meta["LastModified"] + timedelta(days=30)
                and lock["RetainUntilDate"] > datetime.now(UTC)
            )
        except Exception:
            raise BackupRemoteError("Не подтверждена защита версии") from None
        if not valid:
            raise BackupRemoteError("Недостаточная защита версии")

    def _recover(self, record: dict[str, Any], day: date, output: Path | None) -> int:
        key = self._object_key(day)
        version = record.get("version_id")
        if (
            record.get("bucket") != self.bucket
            or record.get("key") != key
            or not isinstance(version, str)
            or not version.strip()
            or version == "null"
        ):
            raise SnapshotError("Неверная привязка квитанции к версии")
        if output is None:
            self._locked(key, version)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            archive = path / ARCHIVE
            self.download(
                key,
                archive,
                version_id=version,
                expected_size=record["size"],
                expected_sha256=record["sha256"],
            )
            receipt = path / RECEIPT
            receipt.write_text(json.dumps(record))
            return restore_snapshot(archive, receipt, output or path / "check")

    def recover(self, journal: Path, day: date, output: Path | None = None) -> int:
        self._journal(journal)
        return self._recover(_read(journal / f"{day}.json", day), day, output)

    def send(self, source: Path, journal: Path, day: date) -> int:
        if not journal.is_dir() or journal.resolve().is_relative_to(source.resolve()):
            raise SnapshotError("Не найден отдельный журнал")
        device = self._journal(journal)
        receipt = journal / f"{day}.json"
        sealed = source / "complete"
        archive = sealed / ARCHIVE
        record = _read(sealed / RECEIPT, day)
        if (
            not stat.S_ISREG(archive.lstat().st_mode)
            or archive.stat().st_size != record["size"]
            or sha256_file(archive) != record["sha256"]
        ):
            raise SnapshotError("Локальная копия повреждена")
        if receipt.exists():
            prior = _read(receipt, day)
            if prior.get("sha256") != record["sha256"]:
                raise SnapshotError("В журнале другой снимок")
            return self._recover(prior, day, None)
        key = self._object_key(day)
        version = self._version(key)
        if version is None:
            policy = self.inspect_policy(30)
            if policy["versioning"] != "ok" or policy["retention"] != "ok":
                raise BackupRemoteError("Не подтверждены версии и срок хранения")
            try:
                lock = self._get_client().get_object_lock_configuration(Bucket=self.bucket)
                mode = lock["ObjectLockConfiguration"]["Rule"]["DefaultRetention"]["Mode"]
            except Exception:
                raise BackupRemoteError("Не подтверждён режим защиты") from None
            if mode != "COMPLIANCE":
                raise BackupRemoteError("Требуется режим COMPLIANCE")
            with tempfile.TemporaryDirectory() as temp:
                restore_snapshot(archive, sealed / RECEIPT, Path(temp) / "local")
            self.upload(archive, key)
            version = self._version(key)
        record.update(bucket=self.bucket, key=key, version_id=version)
        count = self._recover(record, day, None)
        if self._journal(journal) != device:
            raise SnapshotError("Сменился том журнала")
        _publish(receipt, record)
        return count
