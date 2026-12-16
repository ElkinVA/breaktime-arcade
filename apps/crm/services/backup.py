# ruff: noqa: S608 - SQL built only from fixed commands and internal constants
"""Полный pg_dump + восстановление в ba_restore_check (§2.5).

Использует pg_dump / pg_restore / psql версии 18 (устанавливается в Dockerfile).
Параметры подключения берутся из DATABASE_URL (основной) или POSTGRES_*.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
import os
import re
import stat
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from apps.crm.models.backup import BackupRun
from apps.crm.services.backup_crypto import (
    CIPHER_NAME,
    FORMAT_VERSION,
    LEGACY_FORMAT_VERSION,
    BackupCryptoError,
    BackupFormatError,
    BackupPassphraseError,
    decrypt_file,
    encrypt_file,
    read_header,
    read_header_or_legacy,
    resolve_passphrase,
)
from apps.crm.services.backup_remote import (
    BackupRemoteError,
    BackupTarget,
    S3BackupTarget,
    parse_s3_uri,
)
from apps.crm.services.redaction import redact_text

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
            "user": unquote(p.username or "ba"),
            "password": unquote(p.password or ""),
            "db": unquote((p.path or "/ba").lstrip("/")) or "ba",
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


def _meta(run: BackupRun) -> dict[str, object]:
    """BackupRun.meta is JSON; a legacy/manual NULL must not crash readiness."""
    return run.meta if isinstance(run.meta, dict) else {}


def _finish(run: BackupRun) -> None:
    run.finished_at = timezone.now()
    if run.status == BackupRun.STATUS_SUCCESS:
        # A concurrent readiness probe may have marked a long RUNNING row as
        # stale; success is authoritative and must not keep that warning.
        run.error_message = ""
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


def _redact(text: str, secrets: list[str]) -> str:
    return redact_text(text, secrets)


def _error_secrets(passphrase: str | None = None) -> list[str]:
    """Known secret values that must never reach logs/BackupRun."""
    password = _db_params().get("password", "")
    file_passphrase = ""
    if getattr(settings, "BACKUP_PASSPHRASE_FILE", ""):
        with contextlib.suppress(Exception):
            file_passphrase = resolve_passphrase(required=False) or ""
    values = [
        passphrase or "",
        password,
        unquote(password),
        str(getattr(settings, "S3_ACCESS_KEY", "") or ""),
        str(getattr(settings, "S3_SECRET_KEY", "") or ""),
        os.environ.get("DATABASE_URL", ""),
        str(getattr(settings, "BACKUP_PASSPHRASE", "") or ""),
        file_passphrase,
    ]
    return [value for value in values if value]


def _decode_output(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value or "")


def _safe_error(exc: BaseException, passphrase: str | None = None) -> str:
    if isinstance(exc, subprocess.CalledProcessError):
        raw = (_decode_output(exc.stderr) + _decode_output(exc.stdout)) or str(exc)
    elif isinstance(exc, subprocess.TimeoutExpired):
        raw = f"Команда превысила таймаут: {exc.cmd[0] if exc.cmd else 'unknown'}"
    else:
        raw = str(exc)
    return _redact(raw, _error_secrets(passphrase))


def _expire_stale_runs() -> None:
    """Fail RUNNING rows left by a crashed process; never count them as backups.

    Full backups and restore drills have different worst-case durations: a
    restore can legitimately outlive ``BACKUP_RUNNING_STALE_HOURS`` while it is
    still reading/restoring a large artifact. The longer restore threshold keeps
    retention from treating an active restore as abandoned.
    """
    now = timezone.now()
    full_hours = int(getattr(settings, "BACKUP_RUNNING_STALE_HOURS", 2))
    restore_hours = int(getattr(settings, "BACKUP_RESTORE_STALE_HOURS", 24))
    for run_type, hours in (
        (BackupRun.TYPE_FULL, full_hours),
        (BackupRun.TYPE_RESTORE_CHECK, restore_hours),
    ):
        cutoff = now - timedelta(hours=hours)
        for run in BackupRun.objects.filter(
            type=run_type, status=BackupRun.STATUS_RUNNING, started_at__lt=cutoff
        ):
            run.status = BackupRun.STATUS_FAILED
            run.finished_at = now
            run.error_message = "RUNNING-прогон устарел и не считается успешным бэкапом"
            run.save(update_fields=["status", "finished_at", "error_message"])


def _cleanup_stale_partials(directory: Path) -> None:
    """Remove dot-prefixed partials left by SIGKILL/OOM or a container restart."""
    stale_hours = max(
        int(getattr(settings, "BACKUP_RUNNING_STALE_HOURS", 2)),
        int(getattr(settings, "BACKUP_RESTORE_STALE_HOURS", 24)),
    )
    cutoff = time.time() - stale_hours * 3600
    for path in directory.glob(".*.partial*"):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def _fsync_file(path: Path) -> None:
    with path.open("rb") as stream:
        os.fsync(stream.fileno())


def _fsync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _validate_pg_archive(path: Path) -> None:
    """Reject a truncated/non-custom dump before it can be called a backup."""
    try:
        subprocess.run(  # noqa: S603
            ["pg_restore", "--list", str(path)],  # noqa: S607
            env=_pg_env(),
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            timeout=_command_timeout(),
        )
    except subprocess.CalledProcessError as exc:
        raw = exc.stderr or ""
        detail = (raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw)[:300]
        raise BackupConfigurationError(
            "pg_dump создал файл, который не читается pg_restore"
            + (f": {detail}" if detail else "")
        ) from exc
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        raise BackupConfigurationError("Не удалось проверить PostgreSQL archive") from exc


# --------------------------------------------------------------- full backup
def _error_text(exc: BaseException, passphrase: str | None) -> str:
    return _safe_error(exc, passphrase)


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
    """pg_dump → validate archive → encrypt → upload/verify → atomic finalize.

    The final artifact name appears only after the dump, encryption, local
    integrity and (when configured) remote verification have all succeeded.
    A failed run leaves no partial artifact that readyz/restore could select,
    and never deletes the previous confirmed copy.
    """
    _expire_stale_runs()
    run = BackupRun.objects.create(type=BackupRun.TYPE_FULL, status=BackupRun.STATUS_RUNNING)
    p = _db_params()
    ts = timezone.now().strftime("%Y%m%dT%H%M%SZ")
    run_id = str(run.id)
    # The full run UUID is the unique part; UUIDv7 prefixes share their
    # timestamp and can collide for two runs created in the same millisecond.
    stem = f"ba-{ts}-{run_id}"
    passphrase: str | None = None
    partial_path: Path | None = None
    final_path: Path | None = None
    final_created = False
    logger.info("backup.start run=%s", run.id)

    try:
        _prepare_output_dir(output_dir)
        _cleanup_stale_partials(output_dir)
        required_encryption = bool(getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False))
        upload_required = bool(getattr(settings, "BACKUP_UPLOAD_REQUIRED", False))
        passphrase = resolve_passphrase(required=required_encryption)
        target = _resolve_target(remote_target)
        key_id = str(getattr(settings, "BACKUP_KEY_ID", "v1") or "v1")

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
            subprocess.run(  # noqa: S603 - fixed argv, no shell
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
            _fsync_file(raw_path)
            _validate_pg_archive(raw_path)

            plain_sha256 = _sha256(raw_path)
            plain_size = raw_path.stat().st_size
            meta: dict[str, object] = {
                "plaintext_sha256": plain_sha256,
                "plaintext_size_bytes": plain_size,
                "archive_validated": True,
            }
            suffix = f".dump{ENCRYPTED_SUFFIX}" if passphrase else ".dump"
            final_path = output_dir / f"{stem}{suffix}"
            partial_path = output_dir / f".{stem}.partial{suffix}"
            if final_path.exists() or partial_path.exists():
                raise BackupConfigurationError("Файл бэкапа с таким именем уже существует")

            if passphrase:
                header = encrypt_file(raw_path, partial_path, passphrase, key_id=key_id)
                meta.update(
                    {
                        "encrypted": True,
                        "cipher": CIPHER_NAME,
                        "format_version": header.version,
                        "key_id": header.key_id,
                    }
                )
            else:
                raw_path.replace(partial_path)
                partial_path.chmod(0o600)
                meta["encrypted"] = False
            _fsync_file(partial_path)
            size = partial_path.stat().st_size
            if size == 0:
                raise BackupConfigurationError("Артефакт бэкапа пуст")
            sha = _sha256(partial_path)
            if not sha:
                raise BackupConfigurationError("Не удалось вычислить SHA-256 артефакта")
            meta["sha256"] = sha
            meta["size_bytes"] = size

            remote_uri = ""
            if target is not None:
                remote = target.upload(partial_path, final_path.name)
                if remote.size_bytes != size or remote.sha256 != sha:
                    raise BackupRemoteError(
                        "Метаданные удалённого объекта не совпадают с локальными"
                    )
                if upload_required and not remote.checksum_verified:
                    raise BackupRemoteError("S3 не подтвердил целостность обязательного бэкапа")
                remote_uri = remote.uri
                meta["remote"] = {
                    "uri": remote.uri,
                    "bucket": remote.bucket,
                    "key": remote.key,
                    "size_bytes": remote.size_bytes,
                    "sha256": remote.sha256,
                    "checksum_verified": remote.checksum_verified,
                    "readback_verified": remote.readback_verified,
                    **({"version_id": remote.version_id} if remote.version_id else {}),
                    "verified_at": timezone.now().isoformat(),
                }

            # Commit point: the visible final name exists only after every
            # required step above has succeeded.
            partial_path.replace(final_path)
            final_created = True
            _fsync_dir(output_dir)
            partial_path = None
            run.file_path = str(final_path)
            run.size_bytes = size
            run.sha256 = sha
            run.remote_uri = remote_uri
            run.meta = meta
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
        if partial_path is not None:
            try:
                partial_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("backup: не удалось удалить partial-файл: %s", type(exc).__name__)
        if final_created and run.status != BackupRun.STATUS_SUCCESS and final_path is not None:
            try:
                final_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("backup: не удалось удалить final-файл: %s", type(exc).__name__)
        _finish(run)

    if run.status == BackupRun.STATUS_SUCCESS:
        try:
            _rotate(output_dir, retention_days)
        except Exception as exc:  # noqa: BLE001 - retention must not hide a good backup
            logger.warning("backup: retention failed: %s", type(exc).__name__)
    logger.info(
        "backup.end run=%s status=%s size=%s encrypted=%s remote=%s",
        run.id,
        run.status,
        run.size_bytes,
        bool(_meta(run).get("encrypted")),
        bool(run.remote_uri),
    )
    return run


def _rotate(directory: Path, retention_days: int) -> None:
    # Cover source selection and verification too, before the restore records
    # its source in the database. Defer cleanup if another session is restoring.
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [RESTORE_CHECK_ADVISORY_LOCK_KEY])
        row = cursor.fetchone()
        if row and row[0]:
            _rotate_locked(directory, retention_days)


def _rotate_locked(directory: Path, retention_days: int) -> None:
    """Remove expired local artifacts without deleting the last recovery set.

    Retention never removes a source referenced by an active restore (RUNNING,
    or failed within the restore stale window) and never drops the local set
    below ``BACKUP_MIN_LOCAL_BACKUPS``. Remote retention is intentionally
    separate; a failed upload must not delete local copies.
    """
    cutoff = time.time() - retention_days * 86400
    _cleanup_stale_partials(directory)
    listed: list[Path] = []
    for pattern in ("ba-*.dump", "ba-*.dump.enc"):
        listed.extend(directory.glob(pattern))
    dated: list[tuple[float, Path]] = []
    for path in listed:
        try:
            dated.append((path.stat().st_mtime, path))
        except OSError:
            # A concurrent cleanup may remove a file between glob and stat.
            continue
    dated.sort(key=lambda item: item[0])
    files = [path for _mtime, path in dated]
    keep_min = max(0, int(getattr(settings, "BACKUP_MIN_LOCAL_BACKUPS", 3)))
    if len(files) <= keep_min:
        return
    protected: set[Path] = set()
    restore_stale_hours = int(getattr(settings, "BACKUP_RESTORE_STALE_HOURS", 24))
    restore_cutoff = timezone.now() - timedelta(hours=restore_stale_hours)
    restore_runs = [
        *BackupRun.objects.filter(
            type=BackupRun.TYPE_RESTORE_CHECK, status=BackupRun.STATUS_RUNNING
        ),
        *BackupRun.objects.filter(
            type=BackupRun.TYPE_RESTORE_CHECK,
            status=BackupRun.STATUS_FAILED,
            finished_at__gte=restore_cutoff,
        ),
    ]
    for run in restore_runs:
        source = (run.meta or {}).get("backup_path") if isinstance(run.meta, dict) else None
        if isinstance(source, str) and source:
            with contextlib.suppress(OSError):
                protected.add(Path(source).resolve())
    removable: list[Path] = []
    for path in files:
        with contextlib.suppress(OSError):
            if path.stat().st_mtime < cutoff and path.resolve() not in protected:
                removable.append(path)
    allowed = max(0, len(files) - keep_min)
    for path in removable[:allowed]:
        with contextlib.suppress(OSError):
            path.unlink()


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


TARGET_DB_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
RESERVED_TARGET_DBS = frozenset({"postgres", "template0", "template1"})


def _assert_safe_target(target_db: str, *, allow_service_db: bool = False) -> None:
    if not TARGET_DB_PATTERN.fullmatch(target_db):
        raise RestoreCheckError("Недопустимое имя target DB")
    if target_db in RESERVED_TARGET_DBS:
        raise RestoreCheckError("Target DB зарезервирована PostgreSQL")
    configured = {
        str(connection.settings_dict.get("NAME", "")),
        _db_params()["db"],
    }
    if target_db in configured:
        raise RestoreCheckError("Target DB совпадает с рабочей БД")
    if target_db == RESTORE_CHECK_TARGET_DB and not allow_service_db:
        raise RestoreCheckError("Служебная restore-check DB запрещена для обычного restore")


def _with_restore_lock(run: BackupRun, callback: Callable[[], BackupRun]) -> BackupRun:
    """Выполнить restore под session-level advisory lock.

    Один и тот же открытый cursor удерживает соединение пула от возврата,
    поэтому acquire/unlock выполняются в одной сессии PostgreSQL.
    """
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
                    **run.meta,
                    "advisory_lock": "busy",
                    "advisory_lock_key": RESTORE_CHECK_ADVISORY_LOCK_KEY,
                }
                _finish(run)
                return run
            try:
                return callback()
            except Exception as exc:  # noqa: BLE001 - не оставлять BackupRun RUNNING
                run.status = BackupRun.STATUS_FAILED
                run.error_message = _safe_error(exc)
                _finish(run)
                return run
            finally:
                try:
                    lock_cursor.execute(
                        "SELECT pg_advisory_unlock(%s)",
                        [RESTORE_CHECK_ADVISORY_LOCK_KEY],
                    )
                except Exception as exc:  # noqa: BLE001 - снятие не скрывает результат
                    logger.warning(
                        "restore: не удалось освободить advisory lock: %s", type(exc).__name__
                    )
                    # Returning a live session to the pool would retain its lock.
                    raw = connection.connection
                    if raw is not None:
                        raw.close()
                    connection.close()
    except Exception as exc:  # noqa: BLE001 - ошибка пула/соединения
        run.status = BackupRun.STATUS_FAILED
        run.error_message = _safe_error(exc)
        _finish(run)
        return run


def run_restore_check(backup_path: Path | None = None, *, use_remote: bool = False) -> BackupRun:
    """Проверка восстановления в фиксированную БД ba_restore_check."""
    run = BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_RUNNING,
        meta={"restore_source": "remote" if use_remote else "local"},
    )
    return _with_restore_lock(
        run,
        lambda: _run_restore_locked(
            run,
            backup_path,
            target_db=RESTORE_CHECK_TARGET_DB,
            drop_after=True,
            remote_key=_latest_verified_remote_key() if use_remote else None,
            allow_service_db=True,
        ),
    )


def run_restore(
    backup_path: Path | None = None,
    *,
    target_db: str,
    remote_key: str | None = None,
    drop_after: bool = False,
    remote_target: BackupTarget | None = None,
) -> BackupRun:
    """Восстановить локальный/удалённый бэкап в явно указанную новую БД.

    Рабочая БД, `postgres` и template-базы запрещены. Для произвольной цели
    БД должна отсутствовать; destructive replace не выполняется автоматически.
    """
    run = BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_RUNNING,
        meta={"restore_source": "remote" if remote_key else "local"},
    )
    return _with_restore_lock(
        run,
        lambda: _run_restore_locked(
            run,
            backup_path,
            target_db=target_db,
            drop_after=drop_after,
            remote_key=remote_key,
            remote_target=remote_target,
        ),
    )


def _parse_verified_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else timezone.make_aware(parsed)


def _artifact_age_hours(run: BackupRun) -> float | None:
    if run.started_at is None:
        return None
    return (timezone.now() - run.started_at).total_seconds() / 3600.0


def _artifact_identity(artifact: Path) -> str:
    info = artifact.stat()
    return f"{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}"


def _artifact_hash_ok(run: BackupRun, artifact: Path) -> bool:
    """Reuse a checksum only while the same file is stable across the probe."""
    if not run.sha256:
        return False
    try:
        identity = _artifact_identity(artifact)
        cache_key = f"ba:backup-hash:v2:{run.id}:{identity}"
        cached = None
        with contextlib.suppress(Exception):
            cached = cache.get(cache_key)
        if cached == run.sha256:
            return _artifact_identity(artifact) == identity
        actual = _sha256(artifact)
        if _artifact_identity(artifact) != identity or actual != run.sha256:
            return False
        ttl = int(getattr(settings, "BACKUP_READINESS_HASH_TTL_SECONDS", 300))
        with contextlib.suppress(Exception):
            cache.set(cache_key, actual, ttl)
        return True
    except OSError:
        return False


def _backup_is_complete(
    run: BackupRun, *, check_hash: bool = True, allow_legacy: bool = False
) -> bool:
    """Учитывать бэкап для readiness только при выполнении обязательных шагов."""
    if not run.sha256 or not run.file_path:
        return False
    meta = _meta(run)
    try:
        artifact = Path(run.file_path)
        info = artifact.stat()
    except OSError:
        return False
    if not artifact.is_file() or info.st_size == 0:
        return False
    if check_hash and not _artifact_hash_ok(run, artifact):
        return False
    if getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False):
        if not (meta.get("encrypted") or Path(run.file_path).name.endswith(ENCRYPTED_SUFFIX)):
            return False
        format_version = meta.get("format_version")
        if allow_legacy and format_version in (None, LEGACY_FORMAT_VERSION):
            # A pre-envelope raw-GPG artifact has no key metadata. Only an
            # explicit restore accepts it; readiness keeps requiring BAENC v1.
            try:
                header, _offset = read_header_or_legacy(artifact)
            except BackupFormatError, OSError:
                return False
            if header.version != LEGACY_FORMAT_VERSION:
                return False
        else:
            if format_version != FORMAT_VERSION:
                return False
            if meta.get("key_id") != str(getattr(settings, "BACKUP_KEY_ID", "v1")):
                return False
            try:
                header, _offset = read_header(artifact)
            except BackupFormatError, OSError:
                return False
            if header.key_id != str(getattr(settings, "BACKUP_KEY_ID", "v1")):
                return False
    if getattr(settings, "BACKUP_UPLOAD_REQUIRED", False):
        remote = meta.get("remote")
        if not run.remote_uri or not isinstance(remote, dict):
            return False
        if not remote.get("checksum_verified"):
            return False
        if remote.get("sha256") != run.sha256:
            return False
        if remote.get("size_bytes") != run.size_bytes:
            return False
        verified_at = _parse_verified_at(remote.get("verified_at"))
        if verified_at is None:
            return False
        max_age = int(getattr(settings, "BACKUP_VERIFY_MAX_AGE_HOURS", 48))
        if (timezone.now() - verified_at).total_seconds() > max_age * 3600:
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


def _latest_restorable_backup() -> BackupRun | None:
    """Latest successful full backup with a readable local artifact.

    Restore is a DR operation: it deliberately does not require a fresh
    off-site verification, otherwise a local copy would be unusable exactly
    when S3 is unavailable. SHA-256/header/archive checks still run later.
    """
    queryset = BackupRun.objects.filter(
        type=BackupRun.TYPE_FULL, status=BackupRun.STATUS_SUCCESS
    ).order_by("-started_at")
    for candidate in queryset:
        if not candidate.file_path or not candidate.sha256:
            continue
        try:
            artifact = Path(candidate.file_path)
            info = artifact.stat()
        except OSError:
            continue
        if artifact.is_file() and info.st_size > 0:
            return candidate
    return None


def _backup_for_remote_key(remote_key: str) -> BackupRun | None:
    queryset = BackupRun.objects.filter(
        type=BackupRun.TYPE_FULL, status=BackupRun.STATUS_SUCCESS
    ).order_by("-started_at")
    for candidate in queryset:
        remote = _meta(candidate).get("remote")
        if isinstance(remote, dict) and remote.get("key") == remote_key:
            return candidate
    return None


def _remote_metadata_valid(run: BackupRun) -> bool:
    if not run.sha256:
        return False
    meta = _meta(run)
    remote = meta.get("remote")
    if not run.remote_uri or not isinstance(remote, dict):
        return False
    if remote.get("uri") != run.remote_uri:
        return False
    if remote.get("sha256") != run.sha256:
        return False
    if remote.get("size_bytes") != run.size_bytes:
        return False
    # A remote restore must never consume an object whose integrity was not
    # confirmed at upload time, regardless of the current readiness mode.
    if not remote.get("checksum_verified"):
        return False
    if getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False):
        if not meta.get("encrypted"):
            return False
        format_version = meta.get("format_version")
        if format_version == FORMAT_VERSION:
            if meta.get("key_id") != str(getattr(settings, "BACKUP_KEY_ID", "v1")):
                return False
        elif format_version not in (None, LEGACY_FORMAT_VERSION):
            return False
    return True


def _target_uri_prefix() -> str | None:
    uri = (getattr(settings, "BACKUP_TARGET_URI", "") or "").strip()
    if not uri:
        return None
    try:
        bucket, prefix = parse_s3_uri(uri)
    except BackupRemoteError:
        return None
    return f"s3://{bucket}/{prefix}/" if prefix else f"s3://{bucket}/"


def _latest_verified_remote_key() -> str:
    """Scheduled verification must exercise the current target, even after local loss."""
    last = _latest_full_backup(complete_only=False)
    prefix = _target_uri_prefix()
    if not last or not prefix or not _remote_metadata_valid(last):
        raise RestoreCheckError("Нет подтверждённой удалённой копии последнего бэкапа")
    _, key = parse_s3_uri(last.remote_uri)
    remote = _meta(last)["remote"]
    if (
        not last.remote_uri.startswith(prefix)
        or not key
        or not isinstance(remote, dict)
        or key != remote.get("key")
    ):
        raise RestoreCheckError("Удалённая копия не соответствует настроенному хранилищу")
    return key


def _validate_restore_archive(path: Path) -> None:
    try:
        subprocess.run(  # noqa: S603
            ["pg_restore", "--list", str(path)],  # noqa: S607
            env=_pg_env(),
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            timeout=_command_timeout(),
        )
    except subprocess.CalledProcessError as exc:
        raw = exc.stderr or ""
        detail = (raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw)[:300]
        raise RestoreCheckError(
            "Архив не читается pg_restore" + (f": {detail}" if detail else "")
        ) from exc
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        raise RestoreCheckError("Не удалось проверить PostgreSQL archive") from exc


def _admin_psql(p: dict[str, str]) -> list[str]:
    return ["psql", "-X", "-h", p["host"], "-p", p["port"], "-U", p["user"], "-d", "postgres"]


def _create_and_restore(
    target_db: str,
    restore_path: Path,
    p: dict[str, str],
    env: dict[str, str],
    *,
    allow_service_db: bool = False,
) -> tuple[int, int, int]:
    """Create only. Never reuse or remove a target, even on a concurrent CREATE."""
    _assert_safe_target(target_db, allow_service_db=allow_service_db)
    base_psql = _admin_psql(p)
    commands = [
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
    for command in commands:
        subprocess.run(  # noqa: S603 - fixed argv, no shell
            command,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=_command_timeout(),
        )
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
        raise RestoreCheckError(f"Обязательных таблиц {required_count} из {len(REQUIRED_TABLES)}")
    if migration_count <= 0:
        raise RestoreCheckError("Таблица django_migrations пуста")
    return table_count, required_count, migration_count


def _run_restore_locked(
    run: BackupRun,
    backup_path: Path | None,
    *,
    target_db: str,
    drop_after: bool,
    remote_key: str | None,
    remote_target: BackupTarget | None = None,
    allow_service_db: bool = False,
) -> BackupRun:
    _assert_safe_target(target_db, allow_service_db=allow_service_db)
    p = _db_params()
    env = _pg_env()
    base_psql = _admin_psql(p)
    remote_dir: tempfile.TemporaryDirectory[str] | None = None
    decrypt_dir: tempfile.TemporaryDirectory[str] | None = None
    backup_run: BackupRun | None = None
    restore_passphrase: str | None = None

    try:
        if remote_key:
            if backup_path is not None:
                raise RestoreCheckError("Укажите либо локальный файл, либо remote key")
            backup_run = _backup_for_remote_key(remote_key)
            if backup_run is None:
                raise RestoreCheckError("Нет BackupRun для указанного remote key")
            if not _remote_metadata_valid(backup_run):
                raise RestoreCheckError("Remote-метаданные бэкапа неполны или не подтверждены")
            target_obj = _resolve_target(remote_target)
            if target_obj is None:
                raise RestoreCheckError("Remote target не настроен")
            remote_dir = tempfile.TemporaryDirectory(prefix=".ba-remote-")
            backup_path = Path(remote_dir.name) / "remote-artifact"
            target_obj.download(
                remote_key,
                backup_path,
                expected_size=backup_run.size_bytes,
                expected_sha256=backup_run.sha256,
            )
        elif backup_path is None:
            last = _latest_restorable_backup()
            if last is None:
                raise RestoreCheckError("Нет успешных полных бэкапов")
            backup_run = last
            backup_path = Path(last.file_path)

        if not backup_path.exists():
            raise RestoreCheckError(f"Файл не найден: {backup_path}")
        if backup_path.stat().st_size == 0:
            raise RestoreCheckError(f"Пустой дамп: {backup_path}")
        if backup_run is None:
            backup_run = _backup_run_for(backup_path)
        if backup_run is None or not backup_run.sha256:
            raise RestoreCheckError(f"Нет записи BackupRun с SHA-256 для {backup_path}")
        actual_sha = _sha256(backup_path)
        if actual_sha != backup_run.sha256:
            raise RestoreCheckError("SHA-256 дампа не совпадает с метаданными BackupRun")
        encrypted = bool(_meta(backup_run).get("encrypted")) or backup_path.name.endswith(
            ENCRYPTED_SUFFIX
        )
        if getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False) and not encrypted:
            raise RestoreCheckError("Production restore требует зашифрованный артефакт BAENC/GPG")
        # Restore permissibility is deliberately independent of readiness
        # freshness: an old local copy is the DR fallback when S3 is
        # unavailable. SHA-256, header/key ID, MDC and archive validation below
        # still fail closed if the artifact is incomplete or tampered with.
        run.meta = {
            "backup_path": str(backup_path),
            "backup_run_id": str(backup_run.id),
            "sha256": actual_sha,
            "target_db": target_db,
            "restore_source": "remote" if remote_key else "local",
            **(
                {"remote_key": remote_key, "remote_uri": backup_run.remote_uri}
                if remote_key
                else {}
            ),
        }

        run.save(update_fields=["meta"])
        restore_path = backup_path
        if encrypted:
            header, _offset = read_header_or_legacy(backup_path)
            legacy = header.version == LEGACY_FORMAT_VERSION
            expected_key: str | None = None
            if not legacy:
                if header.version != FORMAT_VERSION:
                    raise RestoreCheckError("Неподдерживаемая версия формата бэкапа")
                expected_key = str(getattr(settings, "BACKUP_KEY_ID", "v1"))
                if header.key_id != expected_key:
                    raise RestoreCheckError(
                        f"Неизвестный key ID артефакта: {header.key_id}; ожидается {expected_key}"
                    )
                meta_key = _meta(backup_run).get("key_id")
                if meta_key is not None and meta_key != header.key_id:
                    raise RestoreCheckError("Key ID артефакта не совпадает с BackupRun")
            passphrase = resolve_passphrase(required=True)
            if passphrase is None:
                raise BackupPassphraseError("Парольная фраза не задана")
            restore_passphrase = passphrase
            decrypt_dir = tempfile.TemporaryDirectory(prefix=".ba-restore-")
            restore_path = Path(decrypt_dir.name) / "restore.dump"
            decrypt_file(
                backup_path,
                restore_path,
                passphrase,
                expected_key_id=expected_key,
                allow_legacy=True,
            )
            expected_plain_sha = _meta(backup_run).get("plaintext_sha256")
            plain_sha = _sha256(restore_path)
            if expected_plain_sha and plain_sha != expected_plain_sha:
                raise RestoreCheckError("SHA-256 расшифрованного дампа не совпадает")
            if restore_path.stat().st_size == 0:
                raise RestoreCheckError("Расшифрованный дамп пуст")
            run.meta = {
                **run.meta,
                "encrypted": True,
                "format_version": header.version,
                "key_id": header.key_id,
                "decrypted_sha256": plain_sha,
            }

        _validate_restore_archive(restore_path)

        if target_db != RESTORE_CHECK_TARGET_DB:
            exists = _psql_scalar(
                base_psql,
                env,
                f"SELECT count(*) FROM pg_database WHERE datname='{target_db}';",
            )
            if exists:
                raise RestoreCheckError("Target DB уже существует; укажите новую/пустую БД")
        if target_db == RESTORE_CHECK_TARGET_DB:
            subprocess.run(  # noqa: S603 - fixed service database
                base_psql + ["-c", f'DROP DATABASE IF EXISTS "{target_db}" WITH (FORCE);'],
                env=env,
                check=True,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=_command_timeout(),
            )
        table_count, required_count, migration_count = _create_and_restore(
            target_db, restore_path, p, env, allow_service_db=allow_service_db
        )
        if _sha256(backup_path) != backup_run.sha256:
            raise RestoreCheckError("SHA-256 дампа изменился во время восстановления")
        run.status = BackupRun.STATUS_SUCCESS
        run.verified_at = timezone.now()
        run.meta = {
            **run.meta,
            "table_count": table_count,
            "required_tables": required_count,
            "migration_count": migration_count,
            "target_retained": not drop_after,
        }
    except RestoreCheckError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = _safe_error(exc, restore_passphrase)
    except (BackupCryptoError, BackupPassphraseError, BackupFormatError) as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Не удалось расшифровать бэкап: {_safe_error(exc, restore_passphrase)}"
    except BackupRemoteError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = (
            f"Не удалось получить remote artifact: {_safe_error(exc, restore_passphrase)}"
        )
    except subprocess.CalledProcessError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = _safe_error(exc, restore_passphrase)
    except subprocess.TimeoutExpired as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = _safe_error(exc, restore_passphrase)
    except FileNotFoundError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Утилита не найдена: {Path(str(exc)).name}"
    except OSError as exc:
        run.status = BackupRun.STATUS_FAILED
        run.error_message = f"Ошибка доступа: {_safe_error(exc, restore_passphrase)}"
    finally:
        if decrypt_dir is not None:
            decrypt_dir.cleanup()
        if remote_dir is not None:
            remote_dir.cleanup()

    if run.status == BackupRun.STATUS_SUCCESS and (
        drop_after or target_db == RESTORE_CHECK_TARGET_DB
    ):
        try:
            subprocess.run(  # noqa: S603 - fixed argv
                base_psql + ["-c", f'DROP DATABASE IF EXISTS "{target_db}" WITH (FORCE);'],
                env=env,
                check=True,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=_command_timeout(),
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            run.status = BackupRun.STATUS_FAILED
            run.verified_at = None
            run.error_message = (
                f"Restore выполнен, но очистка target DB не удалась: {_safe_error(exc)}"
            )

    _finish(run)
    return run


def latest_backup_age_hours() -> float | None:
    """Возраст последнего завершённого full-бэкапа в часах (None если нет)."""
    last = _latest_full_backup(complete_only=True)
    if last is None:
        return None
    return _artifact_age_hours(last)


def _latest_restore_check(
    backup_run_id: str | None = None, *, source: str | None = None
) -> BackupRun | None:
    queryset = BackupRun.objects.filter(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_SUCCESS,
        verified_at__isnull=False,
    ).order_by("-verified_at")
    for candidate in queryset:
        candidate_meta = _meta(candidate)
        if backup_run_id is not None and candidate_meta.get("backup_run_id") != backup_run_id:
            continue
        if source is not None and candidate_meta.get("restore_source") != source:
            continue
        return candidate
    return None


def backup_readiness_status() -> dict[str, object]:
    """Layered DR readiness: local, encrypted, off-site verified, restore-check.

    Production requires the off-site and restore layers; dev/staging may use
    local-only mode explicitly. A RUNNING row is never a backup.
    """
    _expire_stale_runs()
    last = _latest_full_backup(complete_only=False)
    stale_hours = int(getattr(settings, "BA_BACKUP_STALE_HOURS", 48))
    verify_hours = int(getattr(settings, "BACKUP_VERIFY_MAX_AGE_HOURS", 48))
    remote_required = bool(getattr(settings, "BACKUP_UPLOAD_REQUIRED", False))
    restore_required = bool(getattr(settings, "BACKUP_REQUIRE_RESTORE_VERIFICATION", False))
    status: dict[str, object] = {
        "local": "missing",
        "remote": "missing" if remote_required else "disabled",
        "restore": "missing" if restore_required else "disabled",
        "overall": "degraded",
        "backup_run_id": str(last.id) if last is not None else None,
        "age_hours": _artifact_age_hours(last) if last is not None else None,
    }
    if last is None:
        return status

    local = "ok"
    last_meta = _meta(last)
    try:
        artifact = Path(last.file_path) if last.file_path else None
        age = _artifact_age_hours(last)
        if (
            artifact is None
            or not artifact.is_file()
            or artifact.stat().st_size == 0
            or age is None
        ):
            local = "missing"
        elif not _artifact_hash_ok(last, artifact):
            local = "corrupt"
        elif age > stale_hours:
            local = "stale"
        elif getattr(settings, "BACKUP_ENCRYPTION_REQUIRED", False):
            if not last_meta.get("encrypted") or last_meta.get("format_version") != FORMAT_VERSION:
                local = "incomplete"
            elif last_meta.get("key_id") != str(getattr(settings, "BACKUP_KEY_ID", "v1")):
                local = "key_mismatch"
            else:
                header, _offset = read_header(artifact)
                if header.key_id != str(getattr(settings, "BACKUP_KEY_ID", "v1")):
                    local = "key_mismatch"
    except OSError, BackupFormatError:
        local = "fail"
    status["local"] = local

    if remote_required:
        remote = last_meta.get("remote")
        if not (getattr(settings, "BACKUP_TARGET_URI", "") or "").strip():
            status["remote"] = "unconfigured"
        elif not last.remote_uri or not isinstance(remote, dict):
            status["remote"] = "missing"
        elif not remote.get("checksum_verified"):
            status["remote"] = "unverified"
        elif (target_prefix := _target_uri_prefix()) is not None and not last.remote_uri.startswith(
            target_prefix
        ):
            # Evidence from a previous bucket/prefix is not current evidence.
            status["remote"] = "wrong_target"
        elif (
            remote.get("uri") != last.remote_uri
            or remote.get("sha256") != last.sha256
            or remote.get("size_bytes") != last.size_bytes
        ):
            status["remote"] = "mismatch"
        else:
            verified_at = _parse_verified_at(remote.get("verified_at"))
            if verified_at is None:
                status["remote"] = "unverified"
            elif (timezone.now() - verified_at).total_seconds() > verify_hours * 3600:
                status["remote"] = "stale"
            else:
                status["remote"] = "ok"

    remote_restore_required = remote_required and restore_required
    restore_hours = int(getattr(settings, "BACKUP_RESTORE_MAX_AGE_HOURS", 2160))
    if restore_required:
        restore = (
            _latest_restore_check(source="remote")
            if remote_restore_required
            else _latest_restore_check()
        )
        if restore is None:
            if remote_restore_required and _latest_restore_check(source="local"):
                # A local restore-check is not off-site DR evidence.
                status["restore"] = "local_only"
            else:
                status["restore"] = "missing"
        elif restore.verified_at is None:
            status["restore"] = "missing"
        elif (timezone.now() - restore.verified_at).total_seconds() > restore_hours * 3600:
            status["restore"] = "stale"
        else:
            restore_meta = restore.meta if isinstance(restore.meta, dict) else {}
            source_id = restore_meta.get("backup_run_id")
            source: BackupRun | None = None
            if isinstance(source_id, str) and source_id:
                with contextlib.suppress(Exception):
                    source = BackupRun.objects.filter(
                        pk=source_id,
                        type=BackupRun.TYPE_FULL,
                        status=BackupRun.STATUS_SUCCESS,
                    ).first()
            if source is None:
                # A restore of an untracked/foreign backup is not evidence.
                status["restore"] = "missing"
            elif remote_restore_required:
                source_meta = source.meta if isinstance(source.meta, dict) else {}
                remote = source_meta.get("remote")
                expected_key = remote.get("key") if isinstance(remote, dict) else None
                remote_meta_uri = remote.get("uri") if isinstance(remote, dict) else None
                restore_uri = restore_meta.get("remote_uri")
                if not (getattr(settings, "BACKUP_TARGET_URI", "") or "").strip():
                    status["restore"] = "unconfigured"
                elif not restore_uri:
                    status["restore"] = "missing"
                elif (
                    (
                        (target_prefix := _target_uri_prefix()) is not None
                        and (
                            not source.remote_uri.startswith(target_prefix)
                            or not restore_uri.startswith(target_prefix)
                        )
                    )
                    or restore_meta.get("remote_key") != expected_key
                    or restore_uri != remote_meta_uri
                    or restore_uri != source.remote_uri
                ):
                    status["restore"] = "wrong_copy"
                elif not _remote_metadata_valid(source):
                    status["restore"] = "missing"
                else:
                    status["restore"] = "ok"
            elif not _backup_is_complete(source, check_hash=False, allow_legacy=True):
                status["restore"] = "missing"
            else:
                status["restore"] = "ok"

    required = [local]
    if remote_required:
        required.append(str(status["remote"]))
    if restore_required:
        required.append(str(status["restore"]))
    status["overall"] = "ok" if all(value == "ok" for value in required) else "degraded"
    return status
