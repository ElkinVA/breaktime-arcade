from __future__ import annotations

import base64
import hashlib
import io
import logging
import os
import subprocess
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import override_settings

from apps.crm.models.backup import BackupRun
from apps.crm.services.backup import (
    REQUIRED_TABLES,
    RESTORE_CHECK_ADVISORY_LOCK_KEY,
    RESTORE_CHECK_TARGET_DB,
    _pg_env,
    latest_backup_age_hours,
    run_full_backup,
    run_restore,
    run_restore_check,
)
from apps.crm.services.backup_crypto import (
    BackupPassphraseError,
    _gpg_env,
    _run_gpg,
    decrypt_file,
    resolve_passphrase,
    sha256_file,
)
from apps.crm.services.backup_remote import (
    BackupRemoteError,
    RemoteObject,
    S3BackupTarget,
    parse_s3_uri,
)

PASSPHRASE = "correct-horse-battery-staple-001"
_REAL_RUN = subprocess.run
ENCRYPTION = {
    "BACKUP_PASSPHRASE": PASSPHRASE,
    "BACKUP_PASSPHRASE_FILE": "",
    "BACKUP_ENCRYPTION_REQUIRED": True,
    "BACKUP_UPLOAD_REQUIRED": False,
    "BACKUP_TARGET_URI": "",
}


def _fake_pg_dump(cmd, **kwargs):
    if cmd[0] == "gpg":
        return _REAL_RUN(cmd, **kwargs)
    if cmd[0] == "pg_restore":
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")
    Path(cmd[cmd.index("-f") + 1]).write_bytes(b"custom-dump-payload")
    return subprocess.CompletedProcess(cmd, 0)


def _fake_restore_success(cmd, **_kwargs):
    stdout = ""
    if cmd[0] == "psql":
        sql = cmd[-1]
        if "table_name IN" in sql:
            stdout = f"{len(REQUIRED_TABLES)}\n"
        elif "information_schema.tables" in sql:
            stdout = "42\n"
        elif "django_migrations" in sql:
            stdout = "100\n"
    return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")


class FakeTarget:
    def __init__(self, *, fail: bool = False, checksum_verified: bool = True) -> None:
        self.fail = fail
        self.checksum_verified = checksum_verified
        self.uploads: list[tuple[Path, str]] = []

    def upload(self, path: Path, key: str) -> RemoteObject:
        self.uploads.append((path, key))
        if self.fail:
            raise BackupRemoteError("simulated upload failure")
        return RemoteObject(
            uri=f"s3://backup-bucket/prefix/{key}",
            bucket="backup-bucket",
            key=f"prefix/{key}",
            size_bytes=path.stat().st_size,
            sha256=sha256_file(path),
            checksum_verified=self.checksum_verified,
        )


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_full_backup_encrypts_at_rest_and_does_not_keep_plaintext(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)

    run = run_full_backup(tmp_path)

    assert run.status == BackupRun.STATUS_SUCCESS
    assert run.meta["encrypted"] is True
    assert run.meta["cipher"] == "gpg-aes256"
    artifact = Path(run.file_path)
    assert artifact.name.endswith(".dump.enc")
    assert artifact.stat().st_size == run.size_bytes
    assert sha256_file(artifact) == run.sha256
    assert not list(tmp_path.glob("ba-*.dump"))
    assert run.meta["plaintext_sha256"] == sha256_file(
        _decrypt_to_temp(artifact, tmp_path / "decrypted.dump")
    )


def _decrypt_to_temp(source: Path, destination: Path) -> Path:
    decrypt_file(source, destination, PASSPHRASE)
    return destination


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_encrypted_restore_check_roundtrip(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    full = run_full_backup(tmp_path)
    assert full.status == BackupRun.STATUS_SUCCESS

    def restore_runner(cmd, **kwargs):
        if cmd[0] == "gpg":
            return _REAL_RUN(cmd, **kwargs)
        return _fake_restore_success(cmd)

    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", restore_runner)
    run = run_restore_check(Path(full.file_path))

    assert run.status == BackupRun.STATUS_SUCCESS
    assert run.meta["encrypted"] is True
    assert run.meta["decrypted_sha256"] == full.meta["plaintext_sha256"]


@pytest.mark.django_db
@override_settings(**{**ENCRYPTION, "BACKUP_KEY_ID": "v2"})
def test_legacy_raw_gpg_backup_restores_into_new_database(monkeypatch, tmp_path: Path) -> None:
    import uuid

    plaintext = tmp_path / "legacy.dump"
    plaintext.write_bytes(b"custom-dump-payload")
    legacy = tmp_path / "legacy.dump.enc"
    _run_gpg(
        source=plaintext,
        destination=legacy,
        passphrase=PASSPHRASE,
        decrypt=False,
        ciphertext_offset=0,
    )
    full = BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_SUCCESS,
        file_path=str(legacy),
        size_bytes=legacy.stat().st_size,
        sha256=sha256_file(legacy),
        meta={
            "encrypted": True,
            "plaintext_sha256": hashlib.sha256(plaintext.read_bytes()).hexdigest(),
        },
    )

    def restore_runner(cmd, **kwargs):
        if cmd[0] == "gpg":
            return _REAL_RUN(cmd, **kwargs)
        stdout = ""
        if cmd[0] == "psql":
            sql = cmd[-1]
            if "pg_database" in sql:
                stdout = "0"
            elif "table_name IN" in sql:
                stdout = str(len(REQUIRED_TABLES))
            elif "information_schema.tables" in sql:
                stdout = "42"
            elif "django_migrations" in sql:
                stdout = "100"
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", restore_runner)
    target_db = f"ba_legacy_{uuid.uuid4().hex[:8]}"

    run = run_restore(legacy, target_db=target_db)

    assert run.status == BackupRun.STATUS_SUCCESS, run.error_message
    assert run.meta["backup_run_id"] == str(full.id)
    assert run.meta["format_version"] == 0
    assert run.meta["key_id"] == "legacy"
    assert run.meta["target_db"] == target_db


@pytest.mark.django_db
@override_settings(
    **{
        **ENCRYPTION,
        "BACKUP_PASSPHRASE": "",
        "BACKUP_ENCRYPTION_REQUIRED": True,
    }
)
def test_missing_required_passphrase_fails_backup(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "apps.crm.services.backup.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("pg_dump must not run"),
    )

    run = run_full_backup(tmp_path)

    assert run.status == BackupRun.STATUS_FAILED
    assert "BACKUP_PASSPHRASE" in run.error_message


@pytest.mark.django_db
@override_settings(**{**ENCRYPTION, "BACKUP_UPLOAD_REQUIRED": True, "BACKUP_TARGET_URI": ""})
def test_missing_required_target_fails_without_producing_success(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        "apps.crm.services.backup.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("pg_dump must not run"),
    )

    run = run_full_backup(tmp_path)

    assert run.status == BackupRun.STATUS_FAILED
    assert "BACKUP_TARGET_URI" in run.error_message


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_upload_success_records_verified_remote(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    target = FakeTarget()

    run = run_full_backup(tmp_path, remote_target=target)

    assert run.status == BackupRun.STATUS_SUCCESS
    assert run.remote_uri == f"s3://backup-bucket/prefix/{Path(run.file_path).name}"
    assert run.meta["remote"]["checksum_verified"] is True
    assert target.uploads


@pytest.mark.django_db
@override_settings(**{**ENCRYPTION, "BACKUP_UPLOAD_REQUIRED": True, "BACKUP_TARGET_URI": ""})
def test_required_upload_without_checksum_fails(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)

    run = run_full_backup(tmp_path, remote_target=FakeTarget(checksum_verified=False))

    assert run.status == BackupRun.STATUS_FAILED
    assert "целостность" in run.error_message


@pytest.mark.django_db
@override_settings(
    **{
        **ENCRYPTION,
        "BACKUP_UPLOAD_REQUIRED": True,
        "BACKUP_TARGET_URI": "s3://backup-bucket/prefix",
        "BACKUP_REQUIRE_RESTORE_VERIFICATION": False,
    }
)
def test_alert_tracks_failure_while_previous_copy_is_still_ready(monkeypatch, tmp_path):
    from apps.core.operations import _backup_attempt
    from apps.crm.services.backup import backup_readiness_status

    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    for failed in (False, True, False):
        run = run_full_backup(tmp_path, remote_target=FakeTarget(fail=failed))
        assert run.status == ("failed" if failed else "success")
        assert backup_readiness_status()["overall"] == "ok"
        assert next(iter(_backup_attempt())).samples[0].value == int(failed)


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_upload_failure_marks_backup_failed(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)

    run = run_full_backup(tmp_path, remote_target=FakeTarget(fail=True))

    assert run.status == BackupRun.STATUS_FAILED
    assert "upload" in run.error_message.lower()
    assert run.remote_uri == ""


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_corrupted_ciphertext_fails_restore(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    full = run_full_backup(tmp_path)
    artifact = Path(full.file_path)
    artifact.write_bytes(artifact.read_bytes() + b"tampered")
    BackupRun.objects.filter(pk=full.pk).update(sha256=sha256_file(artifact))

    def restore_runner(cmd, **kwargs):
        if cmd[0] == "gpg":
            return _REAL_RUN(cmd, **kwargs)
        return _fake_restore_success(cmd)

    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", restore_runner)
    run = run_restore_check(artifact)

    assert run.status == BackupRun.STATUS_FAILED
    assert "расшифровать" in run.error_message.lower()


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_wrong_passphrase_fails_restore(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    full = run_full_backup(tmp_path)
    artifact = Path(full.file_path)

    def restore_runner(cmd, **kwargs):
        if cmd[0] == "gpg":
            return _REAL_RUN(cmd, **kwargs)
        return _fake_restore_success(cmd)

    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", restore_runner)
    with override_settings(BACKUP_PASSPHRASE="wrong-passphrase-000000"):
        run = run_restore_check(artifact)

    assert run.status == BackupRun.STATUS_FAILED
    assert "расшифровать" in run.error_message.lower()


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_passphrase_never_appears_in_logs_or_argv(monkeypatch, caplog, tmp_path: Path) -> None:
    recorded: list[list[str]] = []

    def runner(cmd, **kwargs):
        recorded.append(list(cmd))
        if cmd[0] == "gpg":
            return _REAL_RUN(cmd, **kwargs)
        if cmd[0] == "pg_restore":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        Path(cmd[cmd.index("-f") + 1]).write_bytes(b"payload")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", runner)
    caplog.set_level(logging.DEBUG)
    run = run_full_backup(tmp_path)

    assert run.status == BackupRun.STATUS_SUCCESS
    assert PASSPHRASE not in caplog.text
    assert all(PASSPHRASE not in " ".join(argv) for argv in recorded)


@pytest.mark.django_db
@override_settings(BACKUP_TARGET_URI="")
def test_parse_s3_uri_rejects_unknown_scheme() -> None:
    assert parse_s3_uri("s3://bucket/prefix") == ("bucket", "prefix")
    with pytest.raises(BackupRemoteError):
        parse_s3_uri("https://bucket/prefix")
    for uri in ("s3://bucket/../other", "s3://bucket/a/./b", "s3://bucket/a\\b"):
        with pytest.raises(BackupRemoteError):
            parse_s3_uri(uri)
    with pytest.raises(BackupRemoteError):
        S3BackupTarget.from_settings()


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_remote_required_ignores_local_only_success_for_readiness(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    full = run_full_backup(tmp_path)
    assert full.status == BackupRun.STATUS_SUCCESS
    with override_settings(BACKUP_UPLOAD_REQUIRED=True):
        assert latest_backup_age_hours() is None


def test_passphrase_file_requires_private_mode(tmp_path: Path) -> None:
    secret_file = tmp_path / "backup.pass"
    secret_file.write_text(PASSPHRASE, encoding="utf-8")
    secret_file.chmod(0o644)
    with (
        override_settings(BACKUP_PASSPHRASE="", BACKUP_PASSPHRASE_FILE=str(secret_file)),
        pytest.raises(BackupPassphraseError),
    ):
        resolve_passphrase(required=True)
    secret_file.chmod(0o600)
    with override_settings(BACKUP_PASSPHRASE="", BACKUP_PASSPHRASE_FILE=str(secret_file)):
        assert resolve_passphrase(required=True) == PASSPHRASE
    with (
        override_settings(BACKUP_PASSPHRASE=PASSPHRASE, BACKUP_PASSPHRASE_FILE=str(secret_file)),
        pytest.raises(BackupPassphraseError, match="взаимоисключающие"),
    ):
        resolve_passphrase(required=True)

    secret_file.write_text("x" * 2000, encoding="utf-8")
    secret_file.chmod(0o600)
    with (
        override_settings(BACKUP_PASSPHRASE="", BACKUP_PASSPHRASE_FILE=str(secret_file)),
        pytest.raises(BackupPassphraseError, match="слишком большой"),
    ):
        resolve_passphrase(required=True)


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_missing_artifact_is_not_ready(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    full = run_full_backup(tmp_path)
    assert full.status == BackupRun.STATUS_SUCCESS
    Path(full.file_path).unlink()

    assert latest_backup_age_hours() is None


def test_s3_target_uploads_and_verifies_size_and_checksum(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact.dump.enc"
    artifact.write_bytes(b"ciphertext")
    digest = bytes.fromhex(sha256_file(artifact))
    calls: dict[str, object] = {}

    class FakeClient:
        exists = False

        def put_object(self, **kwargs):
            calls["put"] = kwargs
            self.exists = True
            return {}

        def head_object(self, **kwargs):
            calls["head"] = kwargs
            if not self.exists:
                raise FakeNotFound()
            return {
                "ContentLength": artifact.stat().st_size,
                "ChecksumSHA256": base64.b64encode(digest).decode(),
            }

    class FakeNotFound(Exception):
        response = {"Error": {"Code": "404"}}

    target = S3BackupTarget("s3://bucket/prefix", client=FakeClient())
    uploaded = target.upload(artifact, "artifact.dump.enc")

    assert uploaded.uri == "s3://bucket/prefix/artifact.dump.enc"
    assert uploaded.checksum_verified is True
    assert uploaded.size_bytes == artifact.stat().st_size
    assert calls["put"]["Bucket"] == "bucket"
    assert calls["put"]["Key"] == "prefix/artifact.dump.enc"
    assert calls["put"]["ChecksumAlgorithm"] == "SHA256"
    assert calls["put"]["ContentMD5"] == "y1RhZ0j93C+2B7nrQxLuPQ=="
    assert calls["put"]["ChecksumSHA256"] == base64.b64encode(digest).decode()
    assert calls["put"]["IfNoneMatch"] == "*"
    assert calls["head"]["Key"] == "prefix/artifact.dump.enc"
    assert calls["head"]["ChecksumMode"] == "ENABLED"


def test_s3_upload_without_server_checksum_uses_readback(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact.dump.enc"
    artifact.write_bytes(b"ciphertext")
    stored = bytearray()

    class FakeClient:
        exists = False

        def put_object(self, **kwargs):
            stored.extend(kwargs["Body"].read())
            self.exists = True
            return {}

        def head_object(self, **kwargs):
            assert kwargs["ChecksumMode"] == "ENABLED"
            if not self.exists:
                raise FakeNotFound()
            return {"ContentLength": len(stored)}

        def get_object(self, **kwargs):
            assert kwargs["ChecksumMode"] == "ENABLED"
            return {"Body": io.BytesIO(bytes(stored))}

    class FakeNotFound(Exception):
        response = {"Error": {"Code": "404"}}

    target = S3BackupTarget("s3://bucket/prefix", client=FakeClient())
    uploaded = target.upload(artifact, "artifact.dump.enc")

    assert bytes(stored) == artifact.read_bytes()
    assert uploaded.checksum_verified is True
    assert uploaded.readback_verified is True
    assert uploaded.size_bytes == artifact.stat().st_size


def test_s3_upload_without_server_checksum_rejects_readback_mismatch(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "artifact.dump.enc"
    artifact.write_bytes(b"ciphertext")
    stored = bytearray()

    class FakeClient:
        exists = False

        def put_object(self, **kwargs):
            stored.extend(kwargs["Body"].read())
            self.exists = True
            return {}

        def head_object(self, **_kwargs):
            if not self.exists:
                raise FakeNotFound()
            return {"ContentLength": len(stored)}

        def get_object(self, **_kwargs):
            return {"Body": io.BytesIO(b"corrupted!"[: len(stored)])}

    class FakeNotFound(Exception):
        response = {"Error": {"Code": "404"}}

    target = S3BackupTarget("s3://bucket/prefix", client=FakeClient())
    with pytest.raises(BackupRemoteError, match="Read-back"):
        target.upload(artifact, "artifact.dump.enc")


def test_s3_upload_rejects_checksum_mismatch(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact.dump.enc"
    artifact.write_bytes(b"ciphertext")
    wrong_digest = hashlib.sha256(b"other").digest()

    class FakeClient:
        exists = False

        def put_object(self, **_kwargs):
            self.exists = True
            return {}

        def head_object(self, **_kwargs):
            if not self.exists:
                raise FakeNotFound()
            return {
                "ContentLength": artifact.stat().st_size,
                "ChecksumSHA256": base64.b64encode(wrong_digest).decode(),
            }

    class FakeNotFound(Exception):
        response = {"Error": {"Code": "404"}}

    target = S3BackupTarget("s3://bucket/prefix", client=FakeClient())
    with pytest.raises(BackupRemoteError, match="SHA-256"):
        target.upload(artifact, "artifact.dump.enc")


@pytest.mark.django_db
@override_settings(**{**ENCRYPTION, "BACKUP_UPLOAD_REQUIRED": True})
def test_full_backup_fails_on_readback_mismatch(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)

    class FakeClient:
        exists = False
        size = 0
        payload = b""

        def put_object(self, **kwargs):
            self.payload = kwargs["Body"].read()
            self.size = len(self.payload)
            self.exists = True
            return {}

        def head_object(self, **_kwargs):
            if not self.exists:
                raise FakeNotFound()
            return {"ContentLength": self.size}

        def get_object(self, **_kwargs):
            return {"Body": io.BytesIO(b"\x00" * self.size)}

    class FakeNotFound(Exception):
        response = {"Error": {"Code": "404"}}

    target = S3BackupTarget("s3://bucket/prefix", client=FakeClient())
    run = run_full_backup(tmp_path, remote_target=target)

    assert run.status == BackupRun.STATUS_FAILED
    assert "Read-back" in run.error_message
    assert run.remote_uri == ""


@pytest.mark.django_db
@override_settings(**ENCRYPTION)
def test_backup_object_names_are_unique_across_retries(monkeypatch, tmp_path: Path) -> None:
    from datetime import UTC, datetime

    fixed = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)
    monkeypatch.setattr("apps.crm.services.backup.timezone.now", lambda: fixed)
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_pg_dump)
    target = FakeTarget()

    first = run_full_backup(tmp_path, remote_target=target)
    second = run_full_backup(tmp_path, remote_target=target)

    assert first.status == BackupRun.STATUS_SUCCESS
    assert second.status == BackupRun.STATUS_SUCCESS, second.error_message
    assert first.id != second.id
    keys = [key for _, key in target.uploads]
    assert len(keys) == 2
    assert keys[0] != keys[1]


def test_child_commands_do_not_inherit_backup_secrets(monkeypatch) -> None:
    monkeypatch.setenv("BACKUP_PASSPHRASE", PASSPHRASE)
    monkeypatch.setenv("BACKUP_PASSPHRASE_FILE", "/run/secrets/backup")
    monkeypatch.setenv("DATABASE_URL", "postgres://ba:db-pass@db:5432/ba")

    pg_env = _pg_env()
    gpg_env = _gpg_env()

    assert "BACKUP_PASSPHRASE" not in pg_env
    assert "BACKUP_PASSPHRASE_FILE" not in pg_env
    assert "DATABASE_URL" not in pg_env
    assert pg_env["PGPASSWORD"] == "db-pass"
    assert "BACKUP_PASSPHRASE" not in gpg_env
    assert "DATABASE_URL" not in gpg_env


@pytest.mark.django_db(transaction=True)
def test_regular_restore_rejects_service_db_before_database_work(monkeypatch) -> None:
    monkeypatch.setattr(
        "apps.crm.services.backup.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("restore must not run"),
    )

    run = run_restore(target_db=RESTORE_CHECK_TARGET_DB)

    assert run.status == BackupRun.STATUS_FAILED
    assert "Служебная" in run.error_message


@pytest.mark.django_db(transaction=True)
def test_restore_backup_command_rejects_service_db(monkeypatch) -> None:
    monkeypatch.setattr(
        "apps.crm.services.backup.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("restore must not run"),
    )

    with pytest.raises(CommandError, match="Служебная"):
        call_command("restore_backup", "--target-db", RESTORE_CHECK_TARGET_DB)


@pytest.mark.django_db(transaction=True)
def test_restore_check_refuses_working_database_as_target(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://ba:secret@db:5432/ba_restore_check")
    monkeypatch.setattr(
        "apps.crm.services.backup.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("restore must not run"),
    )

    run = run_restore_check()

    assert run.status == BackupRun.STATUS_FAILED
    assert "рабочей" in run.error_message


@pytest.mark.django_db(transaction=True)
def test_restore_check_releases_pooled_advisory_lock(monkeypatch, tmp_path: Path) -> None:
    backup = tmp_path / "ba.dump"
    backup.write_bytes(b"dump")
    BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_SUCCESS,
        file_path=str(backup),
        sha256=sha256_file(backup),
        meta={"encrypted": False},
    )
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_restore_success)

    run = run_restore_check(backup)
    assert run.status == BackupRun.STATUS_SUCCESS

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [RESTORE_CHECK_ADVISORY_LOCK_KEY])
        acquired = cursor.fetchone()
        assert acquired is not None and acquired[0] is True
        cursor.execute("SELECT pg_advisory_unlock(%s)", [RESTORE_CHECK_ADVISORY_LOCK_KEY])


def test_restore_wrapper_is_nonempty_and_executable() -> None:
    path = Path("infra/scripts/restore.sh")
    assert path.stat().st_size > 0
    assert os.access(path, os.X_OK)
    text = path.read_text(encoding="utf-8")
    assert "manage.py restore_backup" in text
    assert "--passphrase" not in text
    assert "$BACKUP_PASSPHRASE" not in text


@pytest.mark.django_db(transaction=True)
def test_restore_unlock_failure_discards_session() -> None:
    from apps.crm.services.backup import _with_restore_lock

    run = BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK, status=BackupRun.STATUS_RUNNING
    )

    def interrupt_unlock(execute, sql, params, many, context):
        if "pg_advisory_unlock" in sql:
            raise TimeoutError
        return execute(sql, params, many, context)

    with connection.execute_wrapper(interrupt_unlock):
        assert _with_restore_lock(run, lambda: run) is run
    other = connection.copy()
    try:
        with other.cursor() as cursor:
            cursor.execute(
                "SELECT pg_try_advisory_xact_lock(%s)", [RESTORE_CHECK_ADVISORY_LOCK_KEY]
            )
            assert cursor.fetchone() == (True,)
    finally:
        other.close()


@pytest.mark.parametrize(
    ("put", "head", "read", "expected"),
    [
        ("v1", "v1", "v1", "v1"),
        (None, None, "v2", "v2"),
        ("null", "null", "null", None),
        ("v1", "v2", "v2", "error"),
        ("v1", "v1", "v2", "error"),
        (None, "v1", None, "error"),
    ],
)
def test_upload_binds_version_to_verified_bytes(tmp_path, put, head, read, expected):
    artifact = tmp_path / "copy.dump.enc"
    artifact.write_bytes(b"synthetic")

    class Missing(Exception):
        response = {"Error": {"Code": "404"}}

    class Client:
        exists = False

        def put_object(self, **kwargs):
            self.exists = True
            return {"VersionId": put}

        def head_object(self, **kwargs):
            if not self.exists:
                raise Missing
            return {"ContentLength": artifact.stat().st_size, "VersionId": head}

        def get_object(self, **kwargs):
            return {"Body": io.BytesIO(artifact.read_bytes()), "VersionId": read}

    target = S3BackupTarget("s3://bucket/private", client=Client())
    if expected == "error":
        with pytest.raises(BackupRemoteError, match="Версия объекта"):
            target.upload(artifact, artifact.name)
    else:
        uploaded = target.upload(artifact, artifact.name)
        assert uploaded.readback_verified and uploaded.version_id == expected
