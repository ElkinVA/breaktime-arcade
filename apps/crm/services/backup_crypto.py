"""Шифрование полных бэкапов (§2.5).

Формат ``BAENC`` v1:

``BAENC\\nformat=1\\nkey_id=<id>\\ncipher=gpg-aes256\\n\\n<ciphertext>``

Заголовок не содержит ключевого материала; key ID — несекретная метка для
выбора правильной парольной фразы при ротации. Сам ciphertext — GnuPG
symmetric AES-256 с обязательным MDC; gpg проверяет authentication tag и
отвергает повреждённый/подменённый payload. Шифрование и дешифрование
потоковые: dump не загружается в память целиком.

Парольная фраза:
- берётся из ``BACKUP_PASSPHRASE`` или из файла ``BACKUP_PASSPHRASE_FILE``;
- файл должен быть обычным файлом с режимом не шире 0600;
- передаётся gpg через отдельный pipe (passphrase-fd), не в argv и не в env;
- никогда не попадает в сообщения об ошибках или логи.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from apps.crm.services.redaction import redact_text

MIN_PASSPHRASE_LENGTH = 16
MAX_PASSPHRASE_LENGTH = 1024
CIPHER_NAME = "gpg-aes256"
FORMAT_MAGIC = "BAENC"
FORMAT_VERSION = 1
# Pre-envelope local backups were raw GnuPG streams with no key metadata.
# They remain restorable only through an explicit legacy opt-in.
LEGACY_FORMAT_VERSION = 0
LEGACY_KEY_ID = "legacy"
MAX_HEADER_BYTES = 512
KEY_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DEFAULT_KEY_ID = "v1"


class BackupCryptoError(Exception):
    """Шифрование/дешифрование или конфигурация парольной фразы невозможны."""


class BackupPassphraseError(BackupCryptoError):
    """Парольная фраза отсутствует, пуста или хранится небезопасно."""


class BackupFormatError(BackupCryptoError):
    """Заголовок артефакта отсутствует, повреждён или неизвестен."""


@dataclass(frozen=True, slots=True)
class EncryptionHeader:
    version: int
    key_id: str
    cipher: str


def configured_key_id() -> str:
    key_id = str(getattr(settings, "BACKUP_KEY_ID", "") or DEFAULT_KEY_ID).strip()
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise BackupCryptoError("BACKUP_KEY_ID содержит недопустимые символы")
    return key_id


def _read_passphrase_file(path_value: str) -> str:
    path = Path(path_value)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise BackupPassphraseError(f"Файл парольной фразы недоступен: {exc}") from exc
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise BackupPassphraseError("BACKUP_PASSPHRASE_FILE должен быть обычным файлом")
        if info.st_mode & 0o077:
            raise BackupPassphraseError("BACKUP_PASSPHRASE_FILE должен иметь права не шире 0600")
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            descriptor = -1
            value = stream.read(MAX_PASSPHRASE_LENGTH + 2)
        if len(value) > MAX_PASSPHRASE_LENGTH + 1:
            raise BackupPassphraseError("Файл парольной фразы слишком большой")
    except UnicodeError as exc:
        raise BackupPassphraseError("Не удалось прочитать файл парольной фразы") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    # Разрешаем завершающий перевод строки, который добавляют редакторы и
    # Docker secrets, но не обрезаем значимые пробелы внутри фразы.
    return value.rstrip("\r\n")


def resolve_passphrase(*, required: bool) -> str | None:
    """Вернуть парольную фразу или ``None``, если она не обязательна."""
    value = getattr(settings, "BACKUP_PASSPHRASE", "") or ""
    file_value = getattr(settings, "BACKUP_PASSPHRASE_FILE", "") or ""
    if value and file_value:
        raise BackupPassphraseError("BACKUP_PASSPHRASE и BACKUP_PASSPHRASE_FILE взаимоисключающие")
    if file_value:
        value = _read_passphrase_file(file_value)

    if not value:
        if required:
            raise BackupPassphraseError("BACKUP_PASSPHRASE или BACKUP_PASSPHRASE_FILE обязательны")
        return None
    if "\n" in value or "\r" in value:
        raise BackupPassphraseError("Парольная фраза не должна содержать перевод строки")
    if len(value) < MIN_PASSPHRASE_LENGTH:
        raise BackupPassphraseError(
            f"Парольная фраза должна содержать не менее {MIN_PASSPHRASE_LENGTH} символов"
        )
    if len(value) > MAX_PASSPHRASE_LENGTH:
        raise BackupPassphraseError("Парольная фраза слишком длинная")
    return value


def _gpg_env() -> dict[str, str]:
    """Минимальное окружение gpg без секретов приложения."""
    allowed = {"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "TZ"}
    return {key: os.environ[key] for key in allowed if key in os.environ}


def build_header(key_id: str) -> bytes:
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise BackupCryptoError("key ID содержит недопустимые символы")
    return (
        f"{FORMAT_MAGIC}\nformat={FORMAT_VERSION}\nkey_id={key_id}\ncipher={CIPHER_NAME}\n\n"
    ).encode("ascii")


def read_header(path: Path) -> tuple[EncryptionHeader, int]:
    """Прочитать внешний заголовок; вернуть header и смещение ciphertext."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_HEADER_BYTES)
    except OSError as exc:
        raise BackupFormatError("Не удалось прочитать заголовок артефакта") from exc
    marker = raw.find(b"\n\n")
    if marker < 0:
        raise BackupFormatError("Заголовок артефакта отсутствует или повреждён")
    try:
        lines = raw[:marker].decode("ascii", errors="strict").splitlines()
    except UnicodeDecodeError as exc:
        raise BackupFormatError("Заголовок артефакта повреждён") from exc
    if not lines or lines[0] != FORMAT_MAGIC:
        raise BackupFormatError("Неизвестный формат артефакта")
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if "=" not in line:
            raise BackupFormatError("Повреждённый заголовок артефакта")
        key, value = line.split("=", 1)
        if key in fields:
            raise BackupFormatError("Повреждённый заголовок артефакта")
        fields[key] = value
    if set(fields) != {"format", "key_id", "cipher"}:
        raise BackupFormatError("Заголовок артефакта неполон")
    if fields["format"] != str(FORMAT_VERSION):
        raise BackupFormatError(f"Неподдерживаемая версия формата: {fields['format']}")
    if fields["cipher"] != CIPHER_NAME:
        raise BackupFormatError(f"Неподдерживаемый шифр: {fields['cipher']}")
    if not KEY_ID_PATTERN.fullmatch(fields["key_id"]):
        raise BackupFormatError("Некорректный key ID в заголовке")
    return (
        EncryptionHeader(
            version=FORMAT_VERSION,
            key_id=fields["key_id"],
            cipher=fields["cipher"],
        ),
        marker + 2,
    )


def _has_baenc_magic(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            return stream.read(len(FORMAT_MAGIC)) == FORMAT_MAGIC.encode("ascii")
    except OSError as exc:
        raise BackupFormatError("Не удалось прочитать заголовок артефакта") from exc


def read_header_or_legacy(path: Path) -> tuple[EncryptionHeader, int]:
    """Read a ``BAENC`` header or recognise a raw-GPG legacy artifact.

    A file that starts with the magic but has a malformed/incomplete header
    stays an error. Only files without the magic are treated as pre-envelope
    GnuPG streams; GnuPG still verifies their MDC before any restore.
    """
    try:
        return read_header(path)
    except BackupFormatError:
        if _has_baenc_magic(path):
            raise
        return (
            EncryptionHeader(
                version=LEGACY_FORMAT_VERSION,
                key_id=LEGACY_KEY_ID,
                cipher=CIPHER_NAME,
            ),
            0,
        )


def _redact(text: str, secret: str) -> str:
    return redact_text(text, [secret], limit=300)


def _run_gpg(
    *,
    source: Path,
    destination: Path,
    passphrase: str,
    decrypt: bool,
    ciphertext_offset: int,
    append: bool = False,
) -> None:
    if not source.is_file():
        raise BackupCryptoError("Исходный файл шифрования не найден")
    if source.stat().st_size <= ciphertext_offset:
        raise BackupCryptoError("Артефакт не содержит ciphertext")
    if not append and (destination.exists() or destination.is_symlink()):
        raise BackupCryptoError("Целевой файл шифрования уже существует")

    destination.parent.mkdir(parents=True, exist_ok=True)
    # Временный каталог 0700: gpg создаёт в нём собственный GNUPGHOME.
    with tempfile.TemporaryDirectory(prefix=".ba-gpg-", dir=destination.parent) as home:
        Path(home).chmod(0o700)
        command = [
            "gpg",
            "--batch",
            "--yes",
            "--quiet",
            "--no-tty",
            "--no-symkey-cache",
            "--pinentry-mode",
            "loopback",
            "--homedir",
            home,
            "--output",
            "-",
        ]
        if decrypt:
            command += ["--decrypt"]
        else:
            command += [
                "--symmetric",
                "--force-mdc",
                "--cipher-algo",
                "AES256",
                "--s2k-digest-algo",
                "SHA512",
            ]

        read_fd, write_fd = os.pipe()
        result: subprocess.CompletedProcess[bytes]
        try:
            os.write(write_fd, passphrase.encode("utf-8") + b"\n")
            os.close(write_fd)
            write_fd = -1
            command += ["--passphrase-fd", str(read_fd)]
            with source.open("rb") as source_stream:
                source_stream.seek(ciphertext_offset)
                mode = "ab" if append else "xb"
                with destination.open(mode) as destination_stream:
                    try:
                        result = subprocess.run(  # noqa: S603 - argv фиксирован
                            command,
                            stdin=source_stream,
                            stdout=destination_stream,
                            stderr=subprocess.PIPE,
                            env=_gpg_env(),
                            pass_fds=(read_fd,),
                            check=False,
                            timeout=int(getattr(settings, "BACKUP_COMMAND_TIMEOUT_SECONDS", 3600)),
                        )
                    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
                        destination.unlink(missing_ok=True)
                        if isinstance(exc, FileNotFoundError):
                            raise BackupCryptoError("gpg не найден в runtime-образе") from exc
                        if isinstance(exc, subprocess.TimeoutExpired):
                            raise BackupCryptoError("Операция gpg превысила таймаут") from exc
                        raise BackupCryptoError("Не удалось запустить gpg") from exc
        finally:
            if write_fd >= 0:
                os.close(write_fd)
            os.close(read_fd)

    if result.returncode != 0:
        with contextlib.suppress(OSError):
            destination.unlink(missing_ok=True)
        detail = _redact(
            (result.stderr or b"").decode("utf-8", errors="replace").strip(),
            passphrase,
        )
        operation = "дешифрование" if decrypt else "шифрование"
        raise BackupCryptoError(
            f"gpg {operation} завершилось с ошибкой" + (f": {detail[:300]}" if detail else "")
        )
    if not destination.is_file() or destination.stat().st_size == 0:
        with contextlib.suppress(OSError):
            destination.unlink(missing_ok=True)
        raise BackupCryptoError("gpg не создал непустой результат")
    destination.chmod(0o600)
    with destination.open("rb+") as stream:
        os.fsync(stream.fileno())


def encrypt_file(
    source: Path,
    destination: Path,
    passphrase: str,
    *,
    key_id: str | None = None,
) -> EncryptionHeader:
    """Зашифровать ``source`` в ``destination`` с внешним заголовком."""
    key = configured_key_id() if key_id is None else key_id
    header = build_header(key)
    if destination.exists() or destination.is_symlink():
        raise BackupCryptoError("Целевой файл шифрования уже существует")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(header)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        _run_gpg(
            source=source,
            destination=destination,
            passphrase=passphrase,
            decrypt=False,
            ciphertext_offset=0,
            append=True,
        )
    except Exception:
        with contextlib.suppress(OSError):
            destination.unlink(missing_ok=True)
        raise
    return EncryptionHeader(version=FORMAT_VERSION, key_id=key, cipher=CIPHER_NAME)


def decrypt_file(
    source: Path,
    destination: Path,
    passphrase: str,
    *,
    expected_key_id: str | None = None,
    allow_legacy: bool = False,
) -> EncryptionHeader:
    """Расшифровать артефакт; неизвестный key ID/tag mismatch — fail-closed."""
    if allow_legacy:
        header, offset = read_header_or_legacy(source)
    else:
        header, offset = read_header(source)
    if header.version != LEGACY_FORMAT_VERSION:
        expected = configured_key_id() if expected_key_id is None else expected_key_id
        if header.key_id != expected:
            raise BackupCryptoError(
                f"Неизвестный key ID артефакта: {header.key_id}; ожидается {expected}"
            )
    _run_gpg(
        source=source,
        destination=destination,
        passphrase=passphrase,
        decrypt=True,
        ciphertext_offset=offset,
    )
    return header


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
