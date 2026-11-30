# ruff: noqa: S608 - SQL built only from fixed commands and internal constants
"""Полный pg_dump + восстановление в ba_restore_check (§2.5).

Использует pg_dump / pg_restore / psql версии 18 (устанавливается в Dockerfile).
Параметры подключения берутся из DATABASE_URL (основной) или POSTGRES_*.
"""

from __future__ import annotations

import hashlib
import logging
import os
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.db import connection
from django.utils import timezone

from apps.crm.models.backup import BackupRun
from apps.crm.services.backup_crypto import (
    CIPHER_NAME,
    BackupCryptoError,
    BackupPassphraseError,
    decrypt_file,
    encrypt_file,
    resolve_passphrase,
)
from apps.crm.services.backup_remote import (
    BackupRemoteError,
    BackupTarget,
    S3BackupTarget,
)

logger = logging.getLogger(__name__)

RESTORE_CHECK_TARGET_DB = "ba_restore_check"
# Session advisory-lock, сериализующий проверки восстановления: параллельный
# DROP/CREATE временной БД ломает чужой прогон и даёт ложные ошибки.
# Ключ фиксированный (0x5245434B == "RECK"), помещается в signed int64.
RESTORE_CHECK_ADVISORY_LOCK_KEY = 0x5245434B
RESTORE_CHECK_LOCK_BUSY_MESSAGE = (
    "Проверка восстановления уже выполняется другим процессом; повторный запуск пропущен"
)
REQUIRED_TABLES = (
    "django_migrations",
    "accounts_user",
    "accounts_profile",
    "catalog_game",
    "catalog_game_version",
    "catalog_game_translation",
    "gameplay_session",
    "gameplay_result",
    "gameplay_leaderboard_entry",
    "crm_backup_run",
)


class RestoreCheckError(Exception):
    """A restore completed with an unusable or unexpected database."""


class BackupConfigurationError(Exception):
    """Обязательная настройка резервного копирования отсутствует."""


ENCRYPTED_SUFFIX = ".enc"


# ------------------------------------------------------------------ helpers
def _db_params() -> dict[str, str]:
    url = os.environ.get("DATABASE_URL", "")
    if url:
        p = urlparse(url)
        return {
            "host": p.hostname or "db",
            "port": str(p.port or 5432),
            "user": p.username or "ba",
            "password": p.password or "",
            "db": (p.path or "/ba").lstrip("/") or "ba",
        }
    return {
        "host": os.environ.get("DB_HOST", "db"),
        "port": os.environ.get("DB_PORT", "5432"),
        "user": os.environ.get("POSTGRES_USER", "ba"),
        "password": os.environ.get("POSTGRES_PASSWORD", ""),
        "db": os.environ.get("POSTGRES_DB", "ba"),
    }


def _pg_env() -> dict[str, str]:
    # Minimal allowlist: PostgreSQL utilities must not inherit application
    # secrets (DATABASE_URL, S3 credentials, Django/backup secrets). The backup
    # passphrase is only for gpg (stdin), never for pg_dump/pg_restore.
    allowed = {
        "PATH",
        "HOME",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "LC_MESSAGES",
        "TZ",
        "PGSSLMODE",
        "PGSSLROOTCERT",
        "PGSSLCERT",
        "PGSSLKEY",
        "PGPASSFILE",
        "PGOPTIONS",
        "PGCONNECT_TIMEOUT",
    }
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    p = _db_params()
    if p["password"]:
        env["PGPASSWORD"] = p["password"]
    return env


def _command_timeout() -> int:
    return int(getattr(settings, "BACKUP_COMMAND_TIMEOUT_SECONDS", 3600))


def _prepare_output_dir(output_dir: Path) -> None:
    """Создать BACKUP_DIR и не работать с каталогом, доступным на запись чужим."""
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        info = output_dir.stat()
    except OSError as exc:
        raise BackupConfigurationError(f"BACKUP_DIR недоступен: {exc}") from exc
    if output_dir.is_symlink():
        raise BackupConfigurationError("BACKUP_DIR не должен быть symbolic link")
    if not stat.S_ISDIR(info.st_mode):
        raise BackupConfigurationError("BACKUP_DIR должен быть каталогом")
    if info.st_mode & 0o022:
        raise BackupConfigurationError("BACKUP_DIR не должен быть доступен на запись группе/другим")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _finish(run: BackupRun) -> None:
    run.finished_at = timezone.now()
    run.save(
        update_fields=[
            "finished_at",
            "status",
            "size_bytes",
            "sha256",
            "file_path",
            "remote_uri",
            "error_message",
            "verified_at",
            "meta",
        ]
    )


# --------------------------------------------------------------- full backup
def _error_text(exc: BaseException, passphrase: str | None) -> str:
    if isinstance(exc, subprocess.CalledProcessError):
        text = (exc.stderr or "") + (exc.stdout or "") or str(exc)
    else:
        text = str(exc)
    if passphrase:
        text = text.replace(passphrase, "[redacted]")
    return text[:2000]


def _resolve_target(remote_target: BackupTarget | None) -> BackupTarget | None:
    if remote_target is not None:
        return remote_target
    uri = (getattr(settings, "BACKUP_TARGET_URI", "") or "").strip()
    if uri:
        return S3BackupTarget(uri)
    if getattr(settings, "BACKUP_UPLOAD_REQUIRED", False):
        raise BackupConfigurationError("BACKUP_UPLOAD_REQUIRED=True, но BACKUP_TARGET_URI не задан")
    return None


def run_full_backup(
    output_dir: Path,
    retention_days: int = 30,
    *,
    remote_target: BackupTarget | None = None,
) -> BackupRun:
    """pg_dump → optional encrypt → optional S3 upload → ротация → BackupRun.

    При ``BACKUP_ENCRYPTION_REQUIRED`` отсутствие парольной фразы и при
    ``BACKUP_UPLOAD_REQUIRED`` отсутствие target — ошибка, а не локальный
    «успех». Настроенный, но неудачный upload также переводит прогон в failed.
    """
    run = BackupRun.objects.create(type=BackupRun.TYPE_FULL, status=BackupRun.STATUS_RUNNING)
    p = _db_params()
    ts = timezone.now().strftime("%Y%m%dT%H%M%SZ")
    stem = f"ba-{ts}"
    passphrase: str | None = None
    stored_path: Path | None = None
    logger.info("backup.start run=%s", run.id)

    try:
        _prepare_output_dir(output_dir)
        required_encryption = bool(getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False))
        upload_required = bool(getattr(settings, "BACKUP_UPLOAD_REQUIRED", False))
        passphrase = resolve_passphrase(required=required_encryption)
        target = _resolve_target(remote_target)

        # Временный каталог 0700: до шифрования plaintext не должен лежать
        # рядом с готовыми артефактами дольше одного шага.
        with tempfile.TemporaryDirectory(prefix=".ba-backup-", dir=str(output_dir)) as tmp:
            raw_path = Path(tmp) / f"{stem}.dump"
            cmd = [
                "pg_dump",
                "-h",
                p["host"],
                "-p",
                p["port"],
                "-U",
                p["user"],
                "--format=custom",
                "--compress=9",
                "-f",
                str(raw_path),
                p["db"],
            ]
            # Команда собрана из фиксированных аргументов и DATABASE_URL, не из ввода пользователя.
            subprocess.run(  # noqa: S603
                cmd,
                env=_pg_env(),
                check=True,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=_command_timeout(),
            )
            if not raw_path.is_file() or raw_path.stat().st_size == 0:
                raise BackupConfigurationError("pg_dump создал пустой или отсутствующий дамп")

            plain_sha256 = _sha256(raw_path)
            plain_size = raw_path.stat().st_size
            meta: dict[str, object] = {
                "plaintext_sha256": plain_sha256,
                "plaintext_size_bytes": plain_size,
            }
            if passphrase:
                final_path = output_dir / f"{stem}.dump{ENCRYPTED_SUFFIX}"
                if final_path.exists():
                    raise BackupConfigurationError("Файл бэкапа с таким именем уже существует")
                encrypt_file(raw_path, final_path, passphrase)
                stored_path = final_path
                meta["encrypted"] = True
                meta["cipher"] = CIPHER_NAME
            else:
                final_path = output_dir / f"{stem}.dump"
                if final_path.exists():
                    raise BackupConfigurationError("Файл бэкапа с таким именем уже существует")
                raw_path.replace(final_path)
                stored_path = final_path
                meta["encrypted"] = False
            stored_path.chmod(0o600)
            if stored_path.stat().st_size == 0:
                raise BackupConfigurationError("Артефакт бэкапа пуст")

            run.file_path = str(stored_path)
            run.size_bytes = stored_path.stat().st_size
            run.sha256 = _sha256(stored_path)
            run.meta = meta

            if target is not None:
                remote = target.upload(stored_path, stored_path.name)
                if remote.size_bytes != run.size_bytes or remote.sha256 != run.sha256:
                    raise BackupRemoteError(
                        "Метаданные удалённого объекта не совпадают с локальными"
                    )
                if upload_required and not remote.checksum_verified:
                    raise BackupRemoteError("S3 не подтвердил ChecksumSHA256 обязательного бэкапа")
                run.remote_uri = remote.uri
                run.meta = {
                    **run.meta,
                    "remote": {
                        "uri": remote.uri,
                        "bucket": remote.bucket,
                        "key": remote.key,
                        "size_bytes": remote.size_bytes,
                        "sha256": remote.sha256,
                        "checksum_verified": remote.checksum_verified,
                    },
                }

            run.status = BackupRun.STATUS_SUCCESS
    except (
        BackupCryptoError,
        BackupRemoteError,
        BackupConfigurationError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
        OSError,
    ) as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = _error_text(exc, passphrase)
    except Exception as exc:  # noqa: BLE001 - прогон не должен остаться RUNNING
        run.status = BackupRun.STATUS_FAILED
        run.error_message = _error_text(exc, passphrase)
    finally:
        _finish(run)

    if run.status == BackupRun.STATUS_SUCCESS:
        _rotate(output_dir, retention_days)
    logger.info(
        "backup.end run=%s status=%s size=%s encrypted=%s remote=%s",
        run.id,
        run.status,
        run.size_bytes,
        bool(run.meta.get("encrypted")),
        bool(run.remote_uri),
    )
    return run


def _rotate(directory: Path, retention_days: int) -> None:
    cutoff = time.time() - retention_days * 86400
    for pattern in ("ba-*.dump", "ba-*.dump.enc"):
        for f in directory.glob(pattern):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
            except OSError:
                pass


# ----------------------------------------------------------- restore check
def _backup_run_for(path: Path) -> BackupRun | None:
    return (
        BackupRun.objects.filter(
            type=BackupRun.TYPE_FULL,
            status=BackupRun.STATUS_SUCCESS,
            file_path=str(path),
        )
        .order_by("-started_at")
        .first()
    )


def _psql_scalar(base: list[str], env: dict[str, str], sql: str) -> int:
    result = subprocess.run(  # noqa: S603
        base + ["-t", "-c", sql],
        env=env,
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=_command_timeout(),
    )
    try:
        return int(result.stdout.strip())
    except ValueError as exc:
        raise RestoreCheckError(f"Неожиданный ответ SQL-проверки: {result.stdout!r}") from exc


def _required_tables_sql() -> str:
    names = ",".join(f"'{name}'" for name in REQUIRED_TABLES)
    return (
        "SELECT count(*) FROM information_schema.tables "
        f"WHERE table_schema='public' AND table_name IN ({names});"
    )


def _restore_target_conflicts() -> bool:
    """Не дать restore-check дропнуть БД, которая является рабочей."""
    configured = {str(connection.settings_dict.get("NAME", "")), _db_params()["db"]}
    return RESTORE_CHECK_TARGET_DB in configured


def run_restore_check(backup_path: Path | None = None) -> BackupRun:
    """Восстанавливает дамп в ba_restore_check и проверяет его содержимое.

    Параллельные запуски сериализуются session-level advisory lock: один и
    тот же открытый cursor удерживает соединение пула от возврата, поэтому
    acquire/unlock выполняются в одной сессии PostgreSQL. Второй процесс не
    трогает ba_restore_check и завершается с явным failed-статусом.
    """
    run = BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK, status=BackupRun.STATUS_RUNNING
    )
    if _restore_target_conflicts():
        run.status = BackupRun.STATUS_FAILED
        run.error_message = "Restore-check target совпадает с рабочей БД"
        _finish(run)
        return run
    try:
        with connection.cursor() as lock_cursor:
            lock_cursor.execute(
                "SELECT pg_try_advisory_lock(%s)", [RESTORE_CHECK_ADVISORY_LOCK_KEY]
            )
            row = lock_cursor.fetchone()
            if not (row and row[0]):
                run.status = BackupRun.STATUS_FAILED
                run.error_message = RESTORE_CHECK_LOCK_BUSY_MESSAGE
                run.meta = {
                    "advisory_lock": "busy",
                    "advisory_lock_key": RESTORE_CHECK_ADVISORY_LOCK_KEY,
                }
                _finish(run)
                return run
            try:
                return _run_restore_check_locked(run, backup_path)
            except Exception as exc:  # noqa: BLE001 - не оставлять BackupRun RUNNING
                run.status = BackupRun.STATUS_FAILED
                run.error_message = f"Внутренняя ошибка проверки: {type(exc).__name__}"[:2000]
                _finish(run)
                return run
            finally:
                try:
                    lock_cursor.execute(
                        "SELECT pg_advisory_unlock(%s)",
                        [RESTORE_CHECK_ADVISORY_LOCK_KEY],
                    )
                except Exception as exc:  # noqa: BLE001 - снятие не скрывает результат
                    logger.warning("restore-check: не удалось освободить advisory lock: %s", exc)
    except Exception as exc:  # noqa: BLE001 - ошибка пула/соединения
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Внутренняя ошибка проверки: {type(exc).__name__}"[:2000]
        _finish(run)
        return run


def _backup_is_complete(run: BackupRun) -> bool:
    """Учитывать бэкап для readiness только при выполнении обязательных шагов."""
    if not run.sha256 or not run.file_path:
        return False
    try:
        artifact = Path(run.file_path)
        info = artifact.stat()
    except OSError:
        return False
    if not artifact.is_file() or info.st_size == 0:
        return False
    if getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False) and not run.meta.get("encrypted"):
        return False
    if getattr(settings, "BACKUP_UPLOAD_REQUIRED", False):
        remote = run.meta.get("remote")
        if not run.remote_uri or not isinstance(remote, dict):
            return False
        if not remote.get("checksum_verified"):
            return False
    return True


def _latest_full_backup(*, complete_only: bool) -> BackupRun | None:
    queryset = BackupRun.objects.filter(
        type=BackupRun.TYPE_FULL, status=BackupRun.STATUS_SUCCESS
    ).order_by("-started_at")
    for candidate in queryset:
        if not complete_only or _backup_is_complete(candidate):
            return candidate
    return None


def _run_restore_check_locked(run: BackupRun, backup_path: Path | None) -> BackupRun:
    if backup_path is None:
        last = _latest_full_backup(complete_only=True)
        if last is None:
            run.status = BackupRun.STATUS_FAILED
            run.error_message = "Нет успешных полных бэкапов"
            _finish(run)
            return run
        backup_path = Path(last.file_path)

    if not backup_path.exists():
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Файл не найден: {backup_path}"
        _finish(run)
        return run
    try:
        if backup_path.stat().st_size == 0:
            run.status = BackupRun.STATUS_FAILED
            run.error_message = f"Пустой дамп: {backup_path}"
            _finish(run)
            return run

        backup_run = _backup_run_for(backup_path)
        if backup_run is None or not backup_run.sha256:
            run.status = BackupRun.STATUS_FAILED
            run.error_message = f"Нет записи BackupRun с SHA-256 для {backup_path}"
            _finish(run)
            return run
        if not _backup_is_complete(backup_run):
            run.status = BackupRun.STATUS_FAILED
            run.error_message = (
                "Бэкап не завершён: обязательные encryption/upload шаги не подтверждены"
            )
            _finish(run)
            return run
        actual_sha = _sha256(backup_path)
    except OSError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Ошибка доступа к дампу: {exc}"[:2000]
        _finish(run)
        return run
    if actual_sha != backup_run.sha256:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = "SHA-256 дампа не совпадает с метаданными BackupRun"
        run.meta = {
            "backup_path": str(backup_path),
            "backup_run_id": str(backup_run.id),
            "sha256": actual_sha,
            "expected_sha256": backup_run.sha256,
        }
        _finish(run)
        return run
    run.meta = {
        "backup_path": str(backup_path),
        "backup_run_id": str(backup_run.id),
        "sha256": actual_sha,
    }

    p = _db_params()
    env = _pg_env()
    target_db = RESTORE_CHECK_TARGET_DB
    # psql подключается к базе "postgres" от того же пользователя (суперюзер в контейнере).
    base_psql = ["psql", "-h", p["host"], "-p", p["port"], "-U", p["user"], "-d", "postgres"]

    decrypt_dir: tempfile.TemporaryDirectory[str] | None = None
    restore_path = backup_path
    encrypted = bool(backup_run.meta.get("encrypted")) or backup_path.name.endswith(
        ENCRYPTED_SUFFIX
    )
    if encrypted:
        try:
            passphrase = resolve_passphrase(required=True)
            if passphrase is None:
                raise BackupPassphraseError("Парольная фраза не задана")
            decrypt_dir = tempfile.TemporaryDirectory(prefix=".ba-restore-")
            restore_path = Path(decrypt_dir.name) / "restore.dump"
            decrypt_file(backup_path, restore_path, passphrase)
            expected_plain_sha = backup_run.meta.get("plaintext_sha256")
            plain_sha = _sha256(restore_path)
            if expected_plain_sha and plain_sha != expected_plain_sha:
                raise RestoreCheckError("SHA-256 расшифрованного дампа не совпадает")
            if restore_path.stat().st_size == 0:
                raise RestoreCheckError("Расшифрованный дамп пуст")
            run.meta = {
                **run.meta,
                "encrypted": True,
                "decrypted_sha256": plain_sha,
            }
        except (BackupCryptoError, BackupPassphraseError) as exc:
            run.status = BackupRun.STATUS_FAILED
            run.error_message = f"Не удалось расшифровать бэкап: {exc}"[:2000]
            if decrypt_dir is not None:
                decrypt_dir.cleanup()
            _finish(run)
            return run
        except (RestoreCheckError, OSError) as exc:
            run.status = BackupRun.STATUS_FAILED
            run.error_message = str(exc)[:2000]
            if decrypt_dir is not None:
                decrypt_dir.cleanup()
            _finish(run)
            return run

    commands = [
        base_psql + ["-c", f'DROP DATABASE IF EXISTS "{target_db}" WITH (FORCE);'],
        base_psql + ["-c", f'CREATE DATABASE "{target_db}";'],
        [
            "pg_restore",
            "-h",
            p["host"],
            "-p",
            p["port"],
            "-U",
            p["user"],
            "-d",
            target_db,
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            str(restore_path),
        ],
    ]

    try:
        for c in commands:
            # Команды фиксированы в коде; значения БД приходят из конфигурации.
            subprocess.run(  # noqa: S603
                c,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=_command_timeout(),
            )
        if _sha256(backup_path) != backup_run.sha256:
            raise RestoreCheckError("SHA-256 дампа изменился во время восстановления")
        target_psql = base_psql[:-1] + [target_db]
        table_count = _psql_scalar(
            target_psql,
            env,
            "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';",
        )
        required_count = _psql_scalar(target_psql, env, _required_tables_sql())
        migration_count = _psql_scalar(target_psql, env, "SELECT count(*) FROM django_migrations;")
        if table_count <= 0:
            raise RestoreCheckError("В восстановленной БД нет таблиц")
        if required_count != len(REQUIRED_TABLES):
            raise RestoreCheckError(
                f"Обязательных таблиц {required_count} из {len(REQUIRED_TABLES)}"
            )
        if migration_count <= 0:
            raise RestoreCheckError("Таблица django_migrations пуста")
        run.status = BackupRun.STATUS_SUCCESS
        run.verified_at = timezone.now()
        run.meta = {
            **run.meta,
            "table_count": table_count,
            "required_tables": required_count,
            "migration_count": migration_count,
        }
    except RestoreCheckError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = str(exc)[:2000]
    except subprocess.CalledProcessError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = ((exc.stderr or "") + (exc.stdout or "") or str(exc))[:2000]
    except subprocess.TimeoutExpired as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Команда восстановления превысила таймаут: {exc}"[:2000]
    except FileNotFoundError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Утилита не найдена: {exc}"
    except OSError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Ошибка доступа к дампу: {exc}"[:2000]
    finally:
        if decrypt_dir is not None:
            decrypt_dir.cleanup()

    # Попытка дропнуть временную БД — не фатально при ошибке.
    try:
        subprocess.run(  # noqa: S603
            base_psql + ["-c", f'DROP DATABASE IF EXISTS "{target_db}" WITH (FORCE);'],
            env=env,
            check=False,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=_command_timeout(),
        )
    except Exception as exc:
        # Очистка не должна скрывать результат самой проверки восстановления.
        logger.warning("restore-check: не удалось удалить %s: %s", target_db, exc)

    _finish(run)
    return run


def latest_backup_age_hours() -> float | None:
    """Возраст последнего завершённого full-бэкапа в часах (None если нет)."""
    last = _latest_full_backup(complete_only=True)
    if last is None:
        return None
    return (timezone.now() - last.started_at).total_seconds() / 3600.0
