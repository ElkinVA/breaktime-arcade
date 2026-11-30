"""Абстракция доставки бэкапа во внешнее S3-совместимое хранилище (§2.5).

Модуль не содержит конкретных адресов, регионов или credentials. Значения
берутся из уже существующих ``BACKUP_TARGET_URI`` и ``S3_*``; отсутствие
параметров в production должно приводить к fail-closed, а не к локальному
«успеху».

``BackupTarget`` — минимальный протокол, который можно заменить фейком в
тестах. ``S3BackupTarget`` проверяет размер загруженного объекта и, если
провайдер вернул ChecksumSHA256, сверяет его с локальным SHA-256.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

from django.conf import settings


class BackupRemoteError(Exception):
    """Внешняя доставка бэкапа не выполнена или не подтверждена."""


@dataclass(frozen=True)
class RemoteObject:
    uri: str
    bucket: str
    key: str
    size_bytes: int
    sha256: str
    checksum_verified: bool = False


class BackupTarget(Protocol):
    def upload(self, path: Path, key: str) -> RemoteObject:
        """Загрузить файл и вернуть подтверждённые метаданные."""


def parse_s3_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri.strip())
    if parsed.scheme != "s3" or not parsed.netloc:
        raise BackupRemoteError("BACKUP_TARGET_URI должен иметь вид s3://bucket/prefix")
    prefix = parsed.path.strip("/")
    return parsed.netloc, prefix


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class S3BackupTarget:
    """S3-совместимый target; client можно подменить в тестах."""

    def __init__(self, uri: str, *, client: Any | None = None) -> None:
        self.uri = uri.strip()
        self.bucket, self.prefix = parse_s3_uri(self.uri)
        self._client = client

    @classmethod
    def from_settings(cls) -> S3BackupTarget:
        uri = getattr(settings, "BACKUP_TARGET_URI", "") or ""
        if not uri:
            raise BackupRemoteError("BACKUP_TARGET_URI не задан")
        return cls(uri)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import boto3
        except ImportError as exc:  # pragma: no cover - boto3 is a locked dependency
            raise BackupRemoteError("boto3 не установлен") from exc
        kwargs: dict[str, str] = {}
        endpoint = getattr(settings, "S3_ENDPOINT", "") or ""
        if endpoint.lower().startswith("http://") and not getattr(settings, "DEBUG", False):
            raise BackupRemoteError("S3_ENDPOINT должен использовать HTTPS вне DEBUG")
        region = getattr(settings, "S3_REGION", "") or ""
        access_key = getattr(settings, "S3_ACCESS_KEY", "") or ""
        secret_key = getattr(settings, "S3_SECRET_KEY", "") or ""
        if endpoint:
            kwargs["endpoint_url"] = endpoint
        if region:
            kwargs["region_name"] = region
        if access_key:
            kwargs["aws_access_key_id"] = access_key
        if secret_key:
            kwargs["aws_secret_access_key"] = secret_key
        try:
            self._client = boto3.client("s3", **kwargs)
        except Exception as exc:
            # Не включаем kwargs: там могут быть credentials.
            raise BackupRemoteError(f"Не удалось создать S3-клиент: {type(exc).__name__}") from exc
        return self._client

    def upload(self, path: Path, key: str) -> RemoteObject:
        if not path.is_file() or path.stat().st_size == 0:
            raise BackupRemoteError("Нельзя загрузить пустой или отсутствующий файл")
        remote_key = f"{self.prefix}/{key}" if self.prefix else key
        client = self._get_client()
        local_sha = _sha256_file(path)
        local_size = path.stat().st_size
        try:
            with path.open("rb") as stream:
                client.put_object(
                    Bucket=self.bucket,
                    Key=remote_key,
                    Body=stream,
                    ChecksumAlgorithm="SHA256",
                )
            head = client.head_object(Bucket=self.bucket, Key=remote_key)
        except Exception as exc:
            raise BackupRemoteError(f"Ошибка S3-загрузки: {type(exc).__name__}") from exc

        remote_size = head.get("ContentLength")
        if remote_size != local_size:
            raise BackupRemoteError(
                f"Размер удалённого объекта не совпадает: {remote_size!r} != {local_size}"
            )
        checksum_verified = False
        checksum = head.get("ChecksumSHA256")
        if checksum:
            try:
                decoded = base64.b64decode(checksum).hex()
            except (ValueError, TypeError) as exc:
                raise BackupRemoteError("Некорректная контрольная сумма S3-объекта") from exc
            if decoded != local_sha:
                raise BackupRemoteError("SHA-256 удалённого объекта не совпадает")
            checksum_verified = True
        return RemoteObject(
            uri=f"s3://{self.bucket}/{remote_key}",
            bucket=self.bucket,
            key=remote_key,
            size_bytes=local_size,
            sha256=local_sha,
            checksum_verified=checksum_verified,
        )
