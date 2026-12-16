"""Offline asset snapshots for Linux, from a trusted quiescent filesystem."""

from __future__ import annotations

import hashlib
import json
import shutil
import stat
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from django.conf import settings

from .backup_crypto import (
    configured_key_id,
    decrypt_file,
    encrypt_file,
    resolve_passphrase,
    sha256_file,
)

GROUPS = ("media", "packages", "public", "private", "snapshot")
ARCHIVE = "assets.tar.enc"
RECEIPT = "receipt.json"


class SnapshotError(Exception):
    """The snapshot could not be created or verified."""


def roots() -> dict[str, Path]:
    return {
        "media": Path(settings.MEDIA_ROOT),
        "packages": Path(settings.ZIP_PIPELINE_STORAGE_ROOT) / "packages",
        "public": Path(settings.ZIP_PUBLIC_RUNTIME_ROOT),
        "private": Path(settings.ZIP_CANDIDATE_RUNTIME_ROOT),
        "snapshot": Path(settings.ZIP_CANDIDATE_ASSET_ROOT),
    }


def _name(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (
        len(path.parts) < 2
        or path.parts[0] not in GROUPS
        or ".." in path.parts
        or str(path) != name
        or "\\" in name
        or any(ord(c) < 32 for c in name)
    ):
        raise SnapshotError("Недопустимое имя файла")
    return path


def _inventory(trees: dict[str, Path]) -> dict[str, tuple[int, str]]:
    items = {}
    for group, root in trees.items():
        if not stat.S_ISDIR(root.lstat().st_mode):
            raise SnapshotError("Нет каталога снимка")
        # Path.rglob ignores scandir errors. A partial inventory must fail.
        for folder, dirs, files in root.walk(on_error=_raise_io):
            for sub in dirs:
                if not stat.S_ISDIR((folder / sub).lstat().st_mode):
                    raise SnapshotError("Недопустимый каталог")
            for filename in files:
                source = folder / filename
                info = source.lstat()
                if not stat.S_ISREG(info.st_mode):
                    raise SnapshotError("Допустимы только обычные файлы")
                name = f"{group}/{source.relative_to(root)}"
                _name(name)
                items[name] = (info.st_size, sha256_file(source))
    if not items:
        raise SnapshotError("Пустой снимок")
    return items


def _raise_io(error: OSError) -> None:
    raise error


def _digest(items: dict[str, tuple[int, str]]) -> str:
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()


def _write(raw: Path, trees: dict[str, Path], items: dict[str, tuple[int, str]]) -> None:
    with tarfile.open(raw, "x:") as archive:
        for name, (size, _) in sorted(items.items()):
            group, rel = name.split("/", 1)
            member = tarfile.TarInfo(name)
            member.size = size
            with (trees[group] / rel).open("rb") as source:
                archive.addfile(member, source)


def _check_contents(raw: Path, expected: dict[str, tuple[int, str]]) -> None:
    # Compare the bytes actually archived, even if a writer changed a file
    # and restored its original contents between the two tree scans.
    pending = expected.copy()
    with tarfile.open(raw, "r:") as archive:
        for member in archive:
            stream = archive.extractfile(member)
            if stream is None:
                raise SnapshotError("Не удалось прочитать файл архива")
            with stream:
                state = hashlib.sha256()
                while chunk := stream.read(1 << 20):
                    state.update(chunk)
                digest = state.hexdigest()
            if pending.pop(member.name, None) != (member.size, digest):
                raise SnapshotError("Данные в архиве отличаются от исходных")
    if pending:
        raise SnapshotError("Архив неполон")


def _unpack(raw: Path, target: Path) -> None:
    for group in GROUPS:
        (target / group).mkdir()
    with tarfile.open(raw, "r:") as archive:
        for member in archive:
            path = target / _name(member.name)
            if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or member.issparse():
                raise SnapshotError("Снимок содержит недопустимый объект")
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = archive.extractfile(member)
            if stream is None:
                raise SnapshotError("Пустая запись архива")
            with stream, path.open("xb") as output:
                shutil.copyfileobj(stream, output)


def _publish(staged: Path, output: Path) -> None:
    # Reserve the name exclusively. Consumers use only the completed child.
    output.mkdir(mode=0o700)
    try:
        staged.rename(output / "complete")
    except OSError:
        output.rmdir()
        raise


def create_snapshot(output: Path) -> int:
    started = datetime.now(UTC)
    trees = roots()
    if any(output.resolve().is_relative_to(root.resolve()) for root in trees.values()):
        raise SnapshotError("Результат должен находиться вне источников")
    key = configured_key_id()
    secret = resolve_passphrase(required=True)
    if not secret:
        raise SnapshotError("Нет ключа")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        raw = Path(tmp) / "assets.tar"
        staged = Path(tmp) / "sealed"
        staged.mkdir(mode=0o700)
        encrypted = staged / ARCHIVE
        items = _inventory(trees)
        _write(raw, trees, items)
        _check_contents(raw, items)
        if items != _inventory(trees):
            raise SnapshotError("Данные изменились при копировании")
        encrypt_file(raw, encrypted, secret, key_id=key)
        receipt = {
            "format": 1,
            "created_at": started.isoformat(),
            "key_id": key,
            "size": encrypted.stat().st_size,
            "sha256": sha256_file(encrypted),
            "plaintext_sha256": sha256_file(raw),
            "inventory_sha256": _digest(items),
            "count": len(items),
        }
        (staged / RECEIPT).write_text(json.dumps(receipt, sort_keys=True) + "\n")
        _publish(staged, output)
        return len(items)


def restore_snapshot(encrypted: Path, receipt: Path, output: Path) -> int:
    """The operator supplies an independently trusted receipt and a new destination."""
    if any(not stat.S_ISREG(p.lstat().st_mode) for p in (receipt, encrypted)):
        raise SnapshotError("Ожидаются обычные файлы")
    if receipt.stat().st_size > 4096:
        raise SnapshotError("Недопустимая квитанция")
    record = json.loads(receipt.read_bytes())
    key = configured_key_id()
    if (
        not isinstance(record, dict)
        or any(type(record.get(k)) is not int for k in ("format", "size", "count"))
        or record.get("format") != 1
        or record.get("key_id") != key
        or record.get("size") != encrypted.stat().st_size
        or record.get("sha256") != sha256_file(encrypted)
    ):
        raise SnapshotError("Неверная квитанция или повреждённый объект")
    secret = resolve_passphrase(required=True)
    if not secret:
        raise SnapshotError("Нет ключа")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        raw = Path(tmp) / "assets.tar"
        staged = Path(tmp) / "restored"
        staged.mkdir(mode=0o700)
        decrypt_file(encrypted, raw, secret, expected_key_id=key)
        if record.get("plaintext_sha256") != sha256_file(raw):
            raise SnapshotError("Не совпадает контрольная сумма архива")
        _unpack(raw, staged)
        items = _inventory({group: staged / group for group in GROUPS})
        if record.get("count") != len(items) or record.get("inventory_sha256") != _digest(items):
            raise SnapshotError("Не совпадает состав файлов")
        _publish(staged, output)
        return len(items)
