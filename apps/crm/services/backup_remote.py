"""Абстракция доставки бэкапа во внешнее S3-совместимое хранилище (§2.5).

Модуль не содержит конкретных адресов, регионов или credentials. Значения
берутся из ``BACKUP_TARGET_URI`` и ``S3_*``; отсутствие обязательных
параметров приводит к fail-closed, а не к локальному «успеху».

Контракт target:
- ``upload`` не перезаписывает существующий объект и возвращает только
  подтверждённые размер/hash;
- ``head``/``verify`` проверяют удалённый объект;
- ``download`` потоково скачивает объект и проверяет размер/hash.

``S3BackupTarget`` использует S3 conditional put (``IfNoneMatch="*"``) и
проверяет ``ContentLength`` и ``ChecksumSHA256``, если провайдер их вернул.
Ни URI, ни ошибки не содержат credentials или signed query tokens.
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

    def head(self, key: str) -> RemoteObject | None:
        """Вернуть метаданные объекта или None, если объекта нет."""

    def verify(self, key: str, *, size_bytes: int, sha256: str) -> RemoteObject:
        """Проверить существующий удалённый объект против ожиданий."""

    def download(
        self,
        key: str,
        destination: Path,
        *,
        expected_size: int | None = None,
        expected_sha256: str | None = None,
    ) -> RemoteObject:
        """Потоково скачать объект и проверить его целостность."""


def parse_s3_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri.strip())
    if parsed.scheme != "s3" or not parsed.netloc:
        raise BackupRemoteError("BACKUP_TARGET_URI должен иметь вид s3://bucket/prefix")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise BackupRemoteError("BACKUP_TARGET_URI не должен содержать credentials/query")
    prefix = parsed.path.strip("/")
    return parsed.netloc, prefix


def _validate_key(key: str) -> str:
    if (
        not key
        or key.startswith("/")
        or "\\" in key
        or ".." in key.split("/")
        or any(ord(char) < 32 for char in key)
    ):
        raise BackupRemoteError("Недопустимый remote key")
    return key


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _checksum_hex(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return base64.b64decode(value, validate=True).hex()
    except (ValueError, TypeError) as exc:
        raise BackupRemoteError("Некорректная контрольная сумма S3-объекта") from exc


def _error_code(exc: BaseException) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error")
        if isinstance(error, dict):
            code = str(error.get("Code") or "")
            if code:
                return code[:64]
    return type(exc).__name__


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

    def _remote_key(self, key: str) -> str:
        key = _validate_key(key)
        if not self.prefix:
            return key
        if key.startswith(f"{self.prefix}/"):
            return key
        return f"{self.prefix}/{key}"

    def _object_from_head(self, key: str, head: dict[str, Any]) -> RemoteObject:
        size = head.get("ContentLength")
        if not isinstance(size, int):
            raise BackupRemoteError("S3 не вернул ContentLength")
        checksum = _checksum_hex(head.get("ChecksumSHA256"))
        return RemoteObject(
            uri=f"s3://{self.bucket}/{key}",
            bucket=self.bucket,
            key=key,
            size_bytes=size,
            sha256=checksum or "",
            checksum_verified=checksum is not None,
        )

    def head(self, key: str) -> RemoteObject | None:
        remote_key = self._remote_key(key)
        client = self._get_client()
        try:
            head = client.head_object(Bucket=self.bucket, Key=remote_key, ChecksumMode="ENABLED")
        except Exception as exc:
            if _error_code(exc) in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise BackupRemoteError(f"Ошибка проверки S3-объекта: {_error_code(exc)}") from exc
        return self._object_from_head(remote_key, head)

    def verify(self, key: str, *, size_bytes: int, sha256: str) -> RemoteObject:
        remote = self.head(key)
        if remote is None:
            raise BackupRemoteError("Удалённый объект бэкапа отсутствует")
        if remote.size_bytes != size_bytes:
            raise BackupRemoteError("Размер удалённого объекта не совпадает")
        if remote.checksum_verified and remote.sha256 != sha256:
            raise BackupRemoteError("SHA-256 удалённого объекта не совпадает")
        if not remote.checksum_verified:
            # The provider did not expose a server-side checksum; the caller
            # must decide whether that is acceptable for its required mode.
            return remote
        return remote

    def upload(self, path: Path, key: str) -> RemoteObject:
        if not path.is_file() or path.stat().st_size == 0:
            raise BackupRemoteError("Нельзя загрузить пустой или отсутствующий файл")
        remote_key = self._remote_key(key)
        client = self._get_client()
        local_sha = _sha256_file(path)
        local_size = path.stat().st_size
        if self.head(key) is not None:
            raise BackupRemoteError("Удалённый объект с таким key уже существует")
        try:
            with path.open("rb") as stream:
                client.put_object(
                    Bucket=self.bucket,
                    Key=remote_key,
                    Body=stream,
                    ChecksumAlgorithm="SHA256",
                    IfNoneMatch="*",
                )
        except Exception as exc:
            code = _error_code(exc)
            if code in {"PreconditionFailed", "412"}:
                raise BackupRemoteError("Удалённый объект уже существует") from exc
            raise BackupRemoteError(f"Ошибка S3-загрузки: {code}") from exc
        remote = self.verify(key, size_bytes=local_size, sha256=local_sha)
        return RemoteObject(
            uri=remote.uri,
            bucket=remote.bucket,
            key=remote.key,
            size_bytes=local_size,
            sha256=local_sha,
            checksum_verified=remote.checksum_verified,
        )

    def download(
        self,
        key: str,
        destination: Path,
        *,
        expected_size: int | None = None,
        expected_sha256: str | None = None,
    ) -> RemoteObject:
        remote_key = self._remote_key(key)
        if destination.exists() or destination.is_symlink():
            raise BackupRemoteError("Целевой файл загрузки уже существует")
        client = self._get_client()
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            try:
                response = client.get_object(
                    Bucket=self.bucket, Key=remote_key, ChecksumMode="ENABLED"
                )
            except Exception as exc:
                # Some S3-compatible providers do not implement ChecksumMode;
                # expected SHA-256 verification below remains mandatory.
                if _error_code(exc) not in {"InvalidRequest", "NotImplemented", "501"}:
                    raise
                response = client.get_object(Bucket=self.bucket, Key=remote_key)
            body = response["Body"]
            with destination.open("xb") as stream:
                for chunk in iter(lambda: body.read(1 << 20), b""):
                    stream.write(chunk)
                stream.flush()
            size = destination.stat().st_size
            digest = _sha256_file(destination)
        except BackupRemoteError:
            destination.unlink(missing_ok=True)
            raise
        except Exception as exc:
            destination.unlink(missing_ok=True)
            raise BackupRemoteError(f"Ошибка S3-скачивания: {_error_code(exc)}") from exc
        if size == 0:
            destination.unlink(missing_ok=True)
            raise BackupRemoteError("Скачанный объект пуст")
        if expected_size is not None and size != expected_size:
            destination.unlink(missing_ok=True)
            raise BackupRemoteError("Размер скачанного объекта не совпадает")
        checksum = _checksum_hex(response.get("ChecksumSHA256"))
        if expected_sha256 is not None and digest != expected_sha256:
            destination.unlink(missing_ok=True)
            raise BackupRemoteError("SHA-256 скачанного объекта не совпадает")
        if checksum is not None and checksum != digest:
            destination.unlink(missing_ok=True)
            raise BackupRemoteError("SHA-256 скачанного объекта не совпадает с S3 checksum")
        return RemoteObject(
            uri=f"s3://{self.bucket}/{remote_key}",
            bucket=self.bucket,
            key=remote_key,
            size_bytes=size,
            sha256=digest,
            checksum_verified=checksum is not None,
        )
