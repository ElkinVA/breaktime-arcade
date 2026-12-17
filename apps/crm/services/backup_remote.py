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
import contextlib
import hashlib
import secrets
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, Self, cast
from urllib.parse import urlparse

from django.conf import settings


class BackupRemoteError(Exception):
    """Внешняя доставка бэкапа не выполнена или не подтверждена."""


class _PreconditionFailed(BackupRemoteError):
    """The object store explicitly refused a conditional PUT."""


# AWS S3 single-PUT limit is 5 GB (decimal), not 5 GiB. Keep the cap at or
# below the provider limit; larger artifacts require a separately approved
# multipart path.
MAX_SINGLE_PUT_BYTES = 5_000_000_000


def _close_body(body: Any | None) -> None:
    """Close a StreamingBody without masking the original transfer error."""
    if body is None:
        return
    closer = getattr(body, "close", None)
    if callable(closer):
        with contextlib.suppress(Exception):
            closer()


def valid_version_id(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value != "null"
        and value.isprintable()
        and value.strip() == value
        and len(value.encode()) <= 1024
    )


def _response_version(response: dict[str, Any]) -> str | None:
    version = response.get("VersionId")
    if version is None or version == "null":
        return None
    if not isinstance(version, str) or not valid_version_id(version):
        raise BackupRemoteError("Некорректная версия объекта")
    return version


@dataclass(frozen=True)
class RemoteObject:
    uri: str
    bucket: str
    key: str
    size_bytes: int
    sha256: str
    checksum_verified: bool = False
    readback_verified: bool = False
    version_id: str | None = None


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
    if prefix:
        segments = prefix.split("/")
        if any(
            segment in {"", ".", ".."} or "\\" in segment or any(ord(char) < 32 for char in segment)
            for segment in segments
        ):
            raise BackupRemoteError("Недопустимый prefix в BACKUP_TARGET_URI")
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
    # Multipart uploads produce a composite checksum such as <base64>-N.
    # That is a checksum of part checksums, never the whole-file SHA-256.
    if "-" in value:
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
    def from_settings(cls) -> Self:
        uri = getattr(settings, "BACKUP_TARGET_URI", "") or ""
        if not uri:
            raise BackupRemoteError("BACKUP_TARGET_URI не задан")
        return cls(uri)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import boto3  # type: ignore[import-untyped]
            from botocore.config import Config  # type: ignore[import-untyped]
        except ImportError as exc:  # pragma: no cover - boto3 is a locked dependency
            raise BackupRemoteError("boto3 не установлен") from exc
        kwargs: dict[str, object] = {
            "config": Config(
                # Even the compatibility retry must not acquire an automatic CRC trailer.
                request_checksum_calculation="when_required",
                connect_timeout=int(getattr(settings, "S3_CONNECT_TIMEOUT_SECONDS", 10)),
                read_timeout=int(getattr(settings, "S3_READ_TIMEOUT_SECONDS", 120)),
                retries={
                    "max_attempts": int(getattr(settings, "S3_MAX_ATTEMPTS", 3)),
                    "mode": "standard",
                },
                # Custom S3-compatible endpoints (MinIO and most providers)
                # are reached with path-style addressing; virtual-host style
                # would require a wildcard DNS entry for the bucket host.
                s3={
                    "addressing_style": ("path" if getattr(settings, "S3_ENDPOINT", "") else "auto")
                },
            )
        }
        endpoint = getattr(settings, "S3_ENDPOINT", "") or ""
        if endpoint.lower().startswith("http://") and not getattr(settings, "DEBUG", False):
            raise BackupRemoteError("S3_ENDPOINT должен использовать HTTPS вне DEBUG")
        region = getattr(settings, "S3_REGION", "") or ""
        access_key = getattr(settings, "S3_ACCESS_KEY", "") or ""
        secret_key = getattr(settings, "S3_SECRET_KEY", "") or ""
        if bool(access_key) != bool(secret_key):
            raise BackupRemoteError("S3_ACCESS_KEY и S3_SECRET_KEY должны быть заданы вместе")
        if endpoint and any(char in endpoint for char in ("@", "?", "#")):
            raise BackupRemoteError("S3_ENDPOINT не должен содержать credentials/query")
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

    def inspect_policy(self, minimum_days: int) -> dict[str, str]:
        from .backup_policy import inspect_bucket

        return inspect_bucket(self._get_client(), self.bucket, minimum_days)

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
            version_id=_response_version(head),
            checksum_verified=checksum is not None,
        )

    def _head(self, remote_key: str) -> dict[str, Any]:
        client = self._get_client()
        try:
            return cast(
                dict[str, Any],
                client.head_object(Bucket=self.bucket, Key=remote_key, ChecksumMode="ENABLED"),
            )
        except Exception as exc:
            if _error_code(exc) not in {"InvalidRequest", "NotImplemented", "501"}:
                raise
            # Some S3-compatible providers reject ChecksumMode. Size/hash
            # verification still happens below, including a full read-back when
            # the provider exposes no native checksum.
            return cast(dict[str, Any], client.head_object(Bucket=self.bucket, Key=remote_key))

    def _readback_hash(
        self, remote_key: str, *, expected_size: int | None = None
    ) -> tuple[int, str, str | None]:
        client = self._get_client()
        body: Any | None = None
        try:
            try:
                response = client.get_object(
                    Bucket=self.bucket, Key=remote_key, ChecksumMode="ENABLED"
                )
            except Exception as exc:
                if _error_code(exc) not in {"InvalidRequest", "NotImplemented", "501"}:
                    raise
                response = client.get_object(Bucket=self.bucket, Key=remote_key)
            body = response["Body"]
            digest = hashlib.sha256()
            size = 0
            for chunk in iter(lambda: body.read(1 << 20), b""):
                size += len(chunk)
                if expected_size is not None and size > expected_size:
                    raise BackupRemoteError("Размер удалённого объекта превышает ожидаемый")
                digest.update(chunk)
            return size, digest.hexdigest(), _response_version(response)
        except BackupRemoteError:
            raise
        except Exception as exc:
            raise BackupRemoteError(f"Ошибка read-back S3-объекта: {_error_code(exc)}") from exc
        finally:
            _close_body(body)

    def head(self, key: str) -> RemoteObject | None:
        remote_key = self._remote_key(key)
        try:
            head = self._head(remote_key)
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
        if remote.checksum_verified:
            if remote.sha256 != sha256:
                raise BackupRemoteError("SHA-256 удалённого объекта не совпадает")
            return remote
        # No native ChecksumSHA256 (or a composite multipart checksum): verify
        # the actual bytes with a bounded read-back instead of trusting ETag.
        actual_size, actual_sha, version = self._readback_hash(
            self._remote_key(key), expected_size=size_bytes
        )
        if remote.version_id is not None and version != remote.version_id:
            raise BackupRemoteError("Версия объекта изменилась при чтении")
        if actual_size != size_bytes or actual_sha != sha256:
            raise BackupRemoteError("Read-back SHA-256 удалённого объекта не совпадает")
        return RemoteObject(
            uri=remote.uri,
            bucket=remote.bucket,
            key=remote.key,
            size_bytes=actual_size,
            sha256=actual_sha,
            checksum_verified=True,
            readback_verified=True,
            version_id=version,
        )

    def _put_if_absent(self, path: Path, key: str) -> tuple[str, str | None]:
        remote_key = self._remote_key(key)
        client = self._get_client()
        sha = hashlib.sha256()
        # Content-MD5 is a transport header required by some Object Lock providers.
        # Only SHA-256 is used as the independent integrity check.
        md5 = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                sha.update(chunk)
                md5.update(chunk)
        kwargs = {
            "Bucket": self.bucket,
            "Key": remote_key,
            "IfNoneMatch": "*",
            "ContentMD5": base64.b64encode(md5.digest()).decode("ascii"),
            "ChecksumAlgorithm": "SHA256",
            "ChecksumSHA256": base64.b64encode(sha.digest()).decode("ascii"),
        }
        while True:
            try:
                with path.open("rb") as stream:
                    response = client.put_object(Body=stream, **kwargs)
            except Exception as exc:
                code = _error_code(exc)
                if code in {"PreconditionFailed", "412"}:
                    raise _PreconditionFailed("Удалённый объект уже существует") from exc
                if "ChecksumSHA256" in kwargs and code in {
                    "InvalidRequest",
                    "NotImplemented",
                    "501",
                }:
                    # Retry once without optional SHA headers. verify() still checks the
                    # native digest or rereads the full object against our local SHA-256.
                    del kwargs["ChecksumAlgorithm"], kwargs["ChecksumSHA256"]
                    continue
                raise BackupRemoteError(f"Ошибка S3-загрузки: {code}") from exc
            return sha.hexdigest(), _response_version(response or {})

    def upload(self, path: Path, key: str) -> RemoteObject:
        if not path.is_file() or path.stat().st_size == 0:
            raise BackupRemoteError("Нельзя загрузить пустой или отсутствующий файл")
        local_size = path.stat().st_size
        try:
            max_single_put = int(getattr(settings, "S3_MAX_SINGLE_PUT_BYTES", MAX_SINGLE_PUT_BYTES))
        except (TypeError, ValueError) as exc:
            raise BackupRemoteError("S3_MAX_SINGLE_PUT_BYTES должен быть целым числом") from exc
        if max_single_put <= 0 or max_single_put > MAX_SINGLE_PUT_BYTES:
            raise BackupRemoteError(
                "S3_MAX_SINGLE_PUT_BYTES должен быть положительным и не больше "
                f"{MAX_SINGLE_PUT_BYTES} байт (5 GB)"
            )
        if local_size > max_single_put:
            raise BackupRemoteError(
                "Объект больше лимита single-PUT; требуется multipart upload или уменьшение backup"
            )
        if self.head(key) is not None:
            raise BackupRemoteError("Удалённый объект с таким key уже существует")

        local_sha, uploaded_version = self._put_if_absent(path, key)
        remote = self.verify(key, size_bytes=local_size, sha256=local_sha)
        if uploaded_version is not None and remote.version_id != uploaded_version:
            raise BackupRemoteError("Версия объекта изменилась после загрузки")
        return RemoteObject(
            uri=remote.uri,
            bucket=remote.bucket,
            key=remote.key,
            size_bytes=local_size,
            sha256=local_sha,
            checksum_verified=remote.checksum_verified,
            readback_verified=remote.readback_verified,
            version_id=remote.version_id,
        )

    def probe_storage(self) -> None:
        """Write only a synthetic marker and verify the store enforces conditional writes."""
        key = f"probes/{secrets.token_hex(24)}.bin"
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "marker"
            source.write_bytes(b"A" + secrets.token_bytes(63))
            original = self.upload(source, key)
            if original.version_id is None:
                raise BackupRemoteError("Хранилище не подтвердило версию объекта")
            source.write_bytes(b"B" + secrets.token_bytes(63))
            try:
                # A second upload() would stop at the HEAD check without testing the store.
                self._put_if_absent(source, key)
            except _PreconditionFailed:
                pass
            else:
                raise BackupRemoteError("Повторная условная запись не заблокирована")
            latest = self.head(key)
            if latest is None or latest.version_id != original.version_id:
                raise BackupRemoteError("После повторной записи изменилась версия объекта")
            self.download(
                key,
                Path(folder) / "restored",
                expected_size=original.size_bytes,
                expected_sha256=original.sha256,
                version_id=original.version_id,
            )

    def download(
        self,
        key: str,
        destination: Path,
        *,
        expected_size: int | None = None,
        expected_sha256: str | None = None,
        version_id: str | None = None,
    ) -> RemoteObject:
        remote_key = self._remote_key(key)
        if destination.exists() or destination.is_symlink():
            raise BackupRemoteError("Целевой файл загрузки уже существует")
        client = self._get_client()
        destination.parent.mkdir(parents=True, exist_ok=True)
        checksum: str | None = None
        request = {"Bucket": self.bucket, "Key": remote_key}
        if version_id is not None:
            if not valid_version_id(version_id) or not expected_sha256:
                raise BackupRemoteError("Для версии нужны идентификатор и SHA-256")
            request["VersionId"] = version_id
        body: Any | None = None
        try:
            try:
                response = client.get_object(**request, ChecksumMode="ENABLED")
            except Exception as exc:
                # Some S3-compatible providers do not implement ChecksumMode;
                # expected SHA-256 verification below remains mandatory.
                if _error_code(exc) not in {"InvalidRequest", "NotImplemented", "501"}:
                    raise
                response = client.get_object(**request)
            body = response["Body"]
            if version_id is not None and response.get("VersionId") != version_id:
                raise BackupRemoteError("Хранилище не подтвердило требуемую версию")
            # Publish only a verified file. A concurrent writer may have claimed
            # destination during the download. Never unlink or replace its file.
            with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
                partial = Path(directory) / "payload"
                total = 0
                with partial.open("xb") as stream:
                    for chunk in iter(lambda: body.read(1 << 20), b""):
                        total += len(chunk)
                        if expected_size is not None and total > expected_size:
                            raise BackupRemoteError("Размер скачанного объекта превышает ожидаемый")
                        stream.write(chunk)
                size = partial.stat().st_size
                if size == 0:
                    raise BackupRemoteError("Скачанный объект пуст")
                if expected_size is not None and size != expected_size:
                    raise BackupRemoteError("Размер скачанного объекта не совпадает")
                checksum = _checksum_hex(response.get("ChecksumSHA256"))
                if expected_sha256 is None and checksum is None:
                    raise BackupRemoteError("Нет контрольной суммы SHA-256 для проверки")
                digest = _sha256_file(partial)
                if expected_sha256 is not None and digest != expected_sha256:
                    raise BackupRemoteError("SHA-256 скачанного объекта не совпадает")
                if checksum is not None and checksum != digest:
                    raise BackupRemoteError("SHA-256 скачанного объекта не совпадает с S3 checksum")
                destination.hardlink_to(partial)
        except BackupRemoteError:
            raise
        except Exception as exc:
            raise BackupRemoteError(f"Ошибка S3-скачивания: {_error_code(exc)}") from exc
        finally:
            _close_body(body)
        return RemoteObject(
            uri=f"s3://{self.bucket}/{remote_key}",
            bucket=self.bucket,
            key=remote_key,
            size_bytes=size,
            sha256=digest,
            checksum_verified=checksum is not None,
        )
