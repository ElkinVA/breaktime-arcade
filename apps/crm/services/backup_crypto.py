"""Шифрование полных бэкапов (§2.5).

GnuPG уже устанавливается в runtime-образ для проверки ключа PostgreSQL.
Симметричный режим GnuPG использует AES-256 и integrity-protected MDC packet,
поэтому не требует самописной криптографической схемы.

Парольная фраза:
- берётся из ``BACKUP_PASSPHRASE`` или из файла ``BACKUP_PASSPHRASE_FILE``;
- файл должен быть обычным файлом с режимом не шире 0600;
- передаётся только в stdin дочернего процесса, не в argv и не в env;
- никогда не попадает в сообщения об ошибках или логи.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import stat
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings

MIN_PASSPHRASE_LENGTH = 16
CIPHER_NAME = "gpg-aes256"


class BackupCryptoError(Exception):
    """Шифрование/дешифрование или конфигурация парольной фразы невозможны."""


class BackupPassphraseError(BackupCryptoError):
    """Парольная фраза отсутствует, пуста или хранится небезопасно."""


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
            value = stream.read()
    except UnicodeError as exc:
        raise BackupPassphraseError(f"Не удалось прочитать файл парольной фразы: {exc}") from exc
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
    return value


def _gpg_env() -> dict[str, str]:
    """Минимальное окружение gpg без секретов приложения."""
    allowed = {"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "TZ"}
    return {key: os.environ[key] for key in allowed if key in os.environ}


def _run_gpg(*, source: Path, destination: Path, passphrase: str, decrypt: bool) -> None:
    if not source.is_file():
        raise BackupCryptoError("Исходный файл шифрования не найден")
    if source.stat().st_size == 0:
        raise BackupCryptoError("Нельзя шифровать пустой файл")
    if destination.exists() or destination.is_symlink():
        raise BackupCryptoError("Целевой файл шифрования уже существует")

    destination.parent.mkdir(parents=True, exist_ok=True)
    # Временный каталог 0700: gpg создаёт в нём собственный GNUPGHOME.
    with tempfile.TemporaryDirectory(prefix=".ba-gpg-", dir=destination.parent) as home:
        Path(home).chmod(0o700)
        # gpg не должен создавать файл сам: --yes нужен только для output.
        command = [
            "gpg",
            "--batch",
            "--yes",
            "--quiet",
            "--no-tty",
            "--no-symkey-cache",
            "--pinentry-mode",
            "loopback",
            "--passphrase-fd",
            "0",
            "--homedir",
            home,
        ]
        if decrypt:
            command += ["--decrypt", "--output", str(destination), str(source)]
        else:
            command += [
                "--symmetric",
                "--force-mdc",
                "--cipher-algo",
                "AES256",
                "--s2k-digest-algo",
                "SHA512",
                "--output",
                str(destination),
                str(source),
            ]
        try:
            result = subprocess.run(  # noqa: S603 - argv фиксирован, без shell
                command,
                input=passphrase + "\n",
                text=True,
                capture_output=True,
                env=_gpg_env(),
                check=False,
                timeout=int(getattr(settings, "BACKUP_COMMAND_TIMEOUT_SECONDS", 3600)),
            )
        except FileNotFoundError as exc:
            with contextlib.suppress(OSError):
                destination.unlink(missing_ok=True)
            raise BackupCryptoError("gpg не найден в runtime-образе") from exc
        except subprocess.TimeoutExpired as exc:
            with contextlib.suppress(OSError):
                destination.unlink(missing_ok=True)
            raise BackupCryptoError("Операция gpg превысила таймаут") from exc
        except OSError as exc:
            with contextlib.suppress(OSError):
                destination.unlink(missing_ok=True)
            raise BackupCryptoError(f"Не удалось запустить gpg: {exc}") from exc

    if result.returncode != 0:
        with contextlib.suppress(OSError):
            destination.unlink(missing_ok=True)
        detail = _redact((result.stderr or result.stdout or "").strip(), passphrase)
        raise BackupCryptoError(
            "Операция gpg завершилась с ошибкой" + (f": {detail[:500]}" if detail else "")
        )
    if not destination.is_file() or destination.stat().st_size == 0:
        with contextlib.suppress(OSError):
            destination.unlink(missing_ok=True)
        raise BackupCryptoError("gpg не создал непустой результат")
    destination.chmod(0o600)


def _redact(text: str, secret: str) -> str:
    if secret:
        text = text.replace(secret, "[redacted]")
    return text


def encrypt_file(source: Path, destination: Path, passphrase: str) -> None:
    """Зашифровать ``source`` в ``destination``; исходник остаётся вызывающему."""
    _run_gpg(source=source, destination=destination, passphrase=passphrase, decrypt=False)


def decrypt_file(source: Path, destination: Path, passphrase: str) -> None:
    """Расшифровать ``source`` в ``destination``; ошибки целостности — fail-closed."""
    _run_gpg(source=source, destination=destination, passphrase=passphrase, decrypt=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
