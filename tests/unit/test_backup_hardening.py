"""Encryption envelope, upload safety, partial artifacts and DR readiness."""

from __future__ import annotations

import base64
import io
import re
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from django.db import connection
from django.test import override_settings
from django.utils import timezone

from apps.crm.models.backup import BackupRun
from apps.crm.services.backup import (
    BackupConfigurationError,
    _assert_safe_target,
    _safe_error,
    _sha256,
    backup_readiness_status,
    run_full_backup,
)
from apps.crm.services.backup_crypto import (
    LEGACY_FORMAT_VERSION,
    BackupCryptoError,
    _run_gpg,
    decrypt_file,
    encrypt_file,
    read_header,
    read_header_or_legacy,
    sha256_file,
)
from apps.crm.services.backup_remote import BackupRemoteError, S3BackupTarget
from apps.crm.services.redaction import redact_text

PASSPHRASE = "hardening-passphrase-001"
_REAL_RUN = subprocess.run


def _fake_dump(cmd, **kwargs):
    if cmd[0] == "gpg":
        return _REAL_RUN(cmd, **kwargs)
    if cmd[0] == "pg_restore":
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    Path(cmd[cmd.index("-f") + 1]).write_bytes(b"custom-dump-payload")
    return subprocess.CompletedProcess(cmd, 0)


def _plain_settings() -> dict[str, object]:
    return {
        "BACKUP_PASSPHRASE": "",
        "BACKUP_PASSPHRASE_FILE": "",
        "BACKUP_ENCRYPTION_REQUIRED": False,
        "BACKUP_UPLOAD_REQUIRED": False,
        "BACKUP_TARGET_URI": "",
    }


def test_encryption_header_rejects_unknown_key_and_tamper(tmp_path: Path) -> None:
    source = tmp_path / "dump"
    source.write_bytes(b"postgres-custom-archive")
    encrypted = tmp_path / "artifact.enc"

    header = encrypt_file(source, encrypted, PASSPHRASE, key_id="key-one")
    parsed, _offset = read_header(encrypted)
    assert header.key_id == "key-one"
    assert parsed.key_id == "key-one"
    assert parsed.version == 1

    with pytest.raises(BackupCryptoError, match="key ID"):
        decrypt_file(
            encrypted,
            tmp_path / "out.dump",
            PASSPHRASE,
            expected_key_id="key-two",
        )

    with pytest.raises(BackupCryptoError):
        decrypt_file(
            encrypted,
            tmp_path / "wrong.dump",
            "wrong-passphrase-000000",
            expected_key_id="key-one",
        )

    data = bytearray(encrypted.read_bytes())
    data[-1] ^= 0xFF
    encrypted.write_bytes(bytes(data))
    with pytest.raises(BackupCryptoError):
        decrypt_file(
            encrypted,
            tmp_path / "tampered.dump",
            PASSPHRASE,
            expected_key_id="key-one",
        )
    assert not (tmp_path / "tampered.dump").exists()


def test_legacy_headerless_gpg_artifact_requires_explicit_opt_in(tmp_path: Path) -> None:
    plaintext = tmp_path / "legacy.dump"
    plaintext.write_bytes(b"postgres-custom-archive")
    legacy = tmp_path / "legacy.dump.enc"
    _run_gpg(
        source=plaintext,
        destination=legacy,
        passphrase=PASSPHRASE,
        decrypt=False,
        ciphertext_offset=0,
    )
    assert not legacy.read_bytes().startswith(b"BAENC")
    header, offset = read_header_or_legacy(legacy)
    assert header.version == LEGACY_FORMAT_VERSION
    assert header.key_id == "legacy"
    assert offset == 0

    with pytest.raises(BackupCryptoError):
        decrypt_file(legacy, tmp_path / "strict.dump", PASSPHRASE)

    decrypted = decrypt_file(
        legacy,
        tmp_path / "legacy-restored.dump",
        PASSPHRASE,
        allow_legacy=True,
    )
    assert decrypted.version == LEGACY_FORMAT_VERSION
    assert (tmp_path / "legacy-restored.dump").read_bytes() == plaintext.read_bytes()


@pytest.mark.django_db
def test_archive_validation_failure_leaves_no_artifact(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_dump)
    monkeypatch.setattr(
        "apps.crm.services.backup._validate_pg_archive",
        lambda _path: (_ for _ in ()).throw(BackupConfigurationError("bad archive")),
    )
    previous = tmp_path / "confirmed.dump"
    previous.write_bytes(b"previous-confirmed-backup")

    with override_settings(**_plain_settings()):
        run = run_full_backup(tmp_path)

    assert run.status == BackupRun.STATUS_FAILED
    assert "bad archive" in run.error_message
    assert previous.read_bytes() == b"previous-confirmed-backup"
    assert not list(tmp_path.glob("ba-*.dump"))


@pytest.mark.django_db
def test_upload_sees_only_private_partial_and_final_is_committed(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_dump)
    seen: list[Path] = []

    class Target:
        def upload(self, path: Path, key: str):
            seen.append(path)
            assert path.name.startswith(".")
            assert ".partial" in path.name
            assert not list(tmp_path.glob("ba-*.dump.enc"))
            from apps.crm.services.backup_remote import RemoteObject

            return RemoteObject(
                uri=f"s3://bucket/prefix/{key}",
                bucket="bucket",
                key=f"prefix/{key}",
                size_bytes=path.stat().st_size,
                sha256=sha256_file(path),
                checksum_verified=True,
            )

    with override_settings(
        **{
            **_plain_settings(),
            "BACKUP_PASSPHRASE": PASSPHRASE,
            "BACKUP_ENCRYPTION_REQUIRED": True,
            "BACKUP_UPLOAD_REQUIRED": True,
            "BACKUP_KEY_ID": "k1",
        }
    ):
        run = run_full_backup(tmp_path, remote_target=Target())

    assert run.status == BackupRun.STATUS_SUCCESS, run.error_message
    assert seen and seen[0].name.startswith(".")
    assert Path(run.file_path).name.startswith("ba-")
    assert Path(run.file_path).exists()
    assert not seen[0].exists()


@pytest.mark.django_db
def test_stale_running_row_is_failed_and_not_counted(tmp_path: Path) -> None:
    artifact = tmp_path / "ba.dump"
    artifact.write_bytes(b"dump")
    stale = BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_RUNNING,
        file_path=str(artifact),
        sha256=_sha256(artifact),
    )
    BackupRun.objects.filter(pk=stale.pk).update(started_at=timezone.now() - timedelta(hours=3))

    status = backup_readiness_status()

    stale.refresh_from_db()
    assert stale.status == BackupRun.STATUS_FAILED
    assert status["local"] == "missing"


def test_error_text_redacts_database_and_s3_secrets(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://ba:db-secret-001@db:5432/ba")
    with override_settings(S3_ACCESS_KEY="access-secret-001", S3_SECRET_KEY="s3-secret-001"):
        error = subprocess.CalledProcessError(
            1,
            ["pg_dump"],
            stderr="db-secret-001 s3-secret-001 access-secret-001",
        )
        text = _safe_error(error, "passphrase-secret-001")

    assert "db-secret-001" not in text
    assert "s3-secret-001" not in text
    assert "access-secret-001" not in text
    assert "passphrase-secret-001" not in text
    assert text.count("[redacted]") >= 3


def test_short_secret_redaction_preserves_words_and_redacts_tokens() -> None:
    text = redact_text(
        "bad archive password=ba postgres://ba:ba@db/ba",
        ["ba"],
    )

    assert "bad archive" in text
    assert "password=[redacted]" in text
    assert "postgres://[redacted]:[redacted]@db/[redacted]" in text


def test_short_database_password_does_not_corrupt_backup_error(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://ba:ba@db:5432/ba")
    with override_settings(S3_ACCESS_KEY="", S3_SECRET_KEY="", BACKUP_PASSPHRASE=""):
        error = subprocess.CalledProcessError(1, ["pg_dump"], stderr="bad archive")
        text = _safe_error(error, None)

    assert "bad archive" in text


def test_pg_dump_and_pg_restore_use_matching_supported_major() -> None:
    def major(tool: str) -> int:
        result = subprocess.run(  # noqa: S603 - fixed local client tools
            [tool, "--version"],  # noqa: S607
            check=True,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        match = re.search(r"\(PostgreSQL\)\s+(\d+)", result.stdout)
        assert match, result.stdout
        return int(match.group(1))

    dump_major = major("pg_dump")
    restore_major = major("pg_restore")

    assert dump_major == restore_major
    assert dump_major >= 18


@pytest.mark.django_db
def test_restore_target_safety_rejects_primary_and_reserved() -> None:
    primary = str(connection.settings_dict["NAME"])
    with pytest.raises(Exception, match="рабочей"):
        _assert_safe_target(primary)
    with pytest.raises(Exception, match="зарезерв"):
        _assert_safe_target("postgres")
    with pytest.raises(Exception, match="Недопустимое"):
        _assert_safe_target("Bad-Name;")


class _Client:
    def __init__(self, data: bytes = b"", exists: bool = False) -> None:
        self.data = data
        self.exists = exists
        self.put_called = False

    def put_object(self, **_kwargs):
        self.put_called = True
        self.exists = True
        return {}

    def head_object(self, **_kwargs):
        if not self.exists:
            raise _NotFound()
        return {
            "ContentLength": len(self.data),
            "ChecksumSHA256": base64.b64encode(
                __import__("hashlib").sha256(self.data).digest()
            ).decode(),
        }

    def get_object(self, **_kwargs):
        return {
            "Body": io.BytesIO(self.data),
            "ChecksumSHA256": base64.b64encode(
                __import__("hashlib").sha256(self.data).digest()
            ).decode(),
        }


class _NotFound(Exception):
    response = {"Error": {"Code": "404"}}


def test_s3_upload_refuses_to_overwrite_existing_object(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact"
    artifact.write_bytes(b"ciphertext")
    client = _Client(data=b"existing", exists=True)
    target = S3BackupTarget("s3://bucket/prefix", client=client)

    with pytest.raises(BackupRemoteError, match="уже существует"):
        target.upload(artifact, "artifact")
    assert client.put_called is False


def test_s3_download_verifies_sha_and_removes_bad_file(tmp_path: Path) -> None:
    payload = b"remote-ciphertext"
    client = _Client(data=payload, exists=True)
    target = S3BackupTarget("s3://bucket/prefix", client=client)
    destination = tmp_path / "downloaded"

    remote = target.download(
        "artifact",
        destination,
        expected_size=len(payload),
        expected_sha256=sha256_file_bytes(payload),
    )
    assert remote.sha256 == sha256_file_bytes(payload)

    destination.unlink()
    with pytest.raises(BackupRemoteError, match="SHA-256"):
        target.download(
            "artifact",
            destination,
            expected_size=len(payload),
            expected_sha256="0" * 64,
        )
    assert not destination.exists()


def sha256_file_bytes(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()


@pytest.mark.django_db
def test_readiness_requires_verified_remote_and_restore(tmp_path: Path) -> None:
    artifact = tmp_path / "ba.dump"
    artifact.write_bytes(b"local-artifact")
    now = timezone.now().isoformat()
    full = BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_SUCCESS,
        file_path=str(artifact),
        size_bytes=artifact.stat().st_size,
        sha256=_sha256(artifact),
        remote_uri="s3://bucket/prefix/ba.dump",
        meta={
            "encrypted": False,
            "remote": {
                "uri": "s3://bucket/prefix/ba.dump",
                "key": "prefix/ba.dump",
                "size_bytes": artifact.stat().st_size,
                "sha256": _sha256(artifact),
                "checksum_verified": True,
                "verified_at": now,
            },
        },
    )
    restore = BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_SUCCESS,
        verified_at=timezone.now(),
        meta={
            "backup_run_id": str(full.id),
            "restore_source": "remote",
            "remote_key": "prefix/ba.dump",
            "remote_uri": "s3://bucket/prefix/ba.dump",
        },
    )
    settings = {
        "BACKUP_UPLOAD_REQUIRED": True,
        "BACKUP_ENCRYPTION_REQUIRED": False,
        "BACKUP_TARGET_URI": "s3://bucket/prefix",
        "BACKUP_REQUIRE_RESTORE_VERIFICATION": True,
        "BACKUP_VERIFY_MAX_AGE_HOURS": 48,
    }
    with override_settings(**settings):
        status = backup_readiness_status()
        assert status["overall"] == "ok"
        assert status["remote"] == "ok"
        assert status["restore"] == "ok"

        BackupRun.objects.filter(pk=restore.pk).update(verified_at=None)
        assert backup_readiness_status()["restore"] == "missing"

        BackupRun.objects.filter(pk=full.pk).update(
            meta={
                **full.meta,
                "remote": {**full.meta["remote"], "verified_at": None},
            }
        )
        status = backup_readiness_status()
        assert status["remote"] == "unverified"
        assert status["overall"] == "degraded"

    with override_settings(**{**settings, "BACKUP_TARGET_URI": ""}):
        assert backup_readiness_status()["remote"] == "unconfigured"


def _remote_full_backup(tmp_path: Path, *, key: str = "prefix/ba.dump") -> BackupRun:
    artifact = tmp_path / "ba.dump"
    artifact.write_bytes(b"local-artifact")
    now = timezone.now().isoformat()
    return BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_SUCCESS,
        file_path=str(artifact),
        size_bytes=artifact.stat().st_size,
        sha256=_sha256(artifact),
        remote_uri=f"s3://bucket/{key}",
        meta={
            "encrypted": False,
            "remote": {
                "uri": f"s3://bucket/{key}",
                "key": key,
                "size_bytes": artifact.stat().st_size,
                "sha256": _sha256(artifact),
                "checksum_verified": True,
                "verified_at": now,
            },
        },
    )


def _remote_readiness_settings() -> dict[str, object]:
    return {
        "BACKUP_UPLOAD_REQUIRED": True,
        "BACKUP_ENCRYPTION_REQUIRED": False,
        "BACKUP_TARGET_URI": "s3://bucket/prefix",
        "BACKUP_REQUIRE_RESTORE_VERIFICATION": True,
        "BACKUP_VERIFY_MAX_AGE_HOURS": 48,
    }


def _remote_restore(full: BackupRun, key: str, *, verified_at=None) -> BackupRun:
    return BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_SUCCESS,
        verified_at=verified_at or timezone.now(),
        meta={
            "backup_run_id": str(full.id),
            "restore_source": "remote",
            "remote_key": key,
            "remote_uri": f"s3://bucket/{key}",
        },
    )


@pytest.mark.django_db
def test_local_restore_does_not_satisfy_remote_restore_gate(tmp_path: Path) -> None:
    full = _remote_full_backup(tmp_path)
    BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_SUCCESS,
        verified_at=timezone.now(),
        meta={"backup_run_id": str(full.id), "restore_source": "local"},
    )

    with override_settings(**_remote_readiness_settings()):
        status = backup_readiness_status()

    assert status["restore"] == "local_only"
    assert status["overall"] == "degraded"


@pytest.mark.django_db
def test_remote_restore_with_matching_key_satisfies_restore_gate(tmp_path: Path) -> None:
    full = _remote_full_backup(tmp_path)
    _remote_restore(full, "prefix/ba.dump")

    with override_settings(**_remote_readiness_settings()):
        status = backup_readiness_status()

    assert status["restore"] == "ok"
    assert status["overall"] == "ok"

    with override_settings(**{**_remote_readiness_settings(), "BACKUP_TARGET_URI": ""}):
        status = backup_readiness_status()
    assert status["restore"] == "unconfigured"
    assert status["overall"] == "degraded"


@pytest.mark.django_db
def test_remote_restore_for_another_key_is_rejected(tmp_path: Path) -> None:
    full = _remote_full_backup(tmp_path)
    _remote_restore(full, "prefix/other.dump")

    with override_settings(**_remote_readiness_settings()):
        status = backup_readiness_status()

    assert status["restore"] == "wrong_copy"
    assert status["overall"] == "degraded"


@pytest.mark.django_db
def test_remote_restore_uri_evidence_must_match_exactly(tmp_path: Path) -> None:
    full = _remote_full_backup(tmp_path)
    restore = _remote_restore(full, "prefix/ba.dump")
    settings = _remote_readiness_settings()

    meta = dict(restore.meta)
    meta["remote_uri"] = None
    BackupRun.objects.filter(pk=restore.pk).update(meta=meta)
    with override_settings(**settings):
        status = backup_readiness_status()
    assert status["restore"] == "missing"
    assert status["overall"] == "degraded"

    meta["remote_uri"] = "s3://bucket/prefix/other.dump"
    BackupRun.objects.filter(pk=restore.pk).update(meta=meta)
    with override_settings(**settings):
        status = backup_readiness_status()
    assert status["restore"] == "wrong_copy"
    assert status["overall"] == "degraded"

    meta["remote_uri"] = full.remote_uri
    BackupRun.objects.filter(pk=restore.pk).update(meta=meta)
    full_meta = dict(full.meta)
    full_meta["remote"] = {
        **full.meta["remote"],
        "uri": "s3://bucket/prefix/other.dump",
    }
    BackupRun.objects.filter(pk=full.pk).update(meta=full_meta)
    with override_settings(**settings):
        status = backup_readiness_status()
    assert status["remote"] == "mismatch"
    assert status["restore"] == "wrong_copy"
    assert status["overall"] == "degraded"


@pytest.mark.django_db
def test_missing_or_stale_remote_restore_evidence_is_degraded(tmp_path: Path) -> None:
    full = _remote_full_backup(tmp_path)
    settings = _remote_readiness_settings()

    with override_settings(**settings):
        assert backup_readiness_status()["restore"] == "missing"

    BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_SUCCESS,
        verified_at=timezone.now(),
        meta={
            "backup_run_id": "another-backup",
            "restore_source": "remote",
            "remote_key": "prefix/ba.dump",
            "remote_uri": "s3://bucket/prefix/ba.dump",
        },
    )
    with override_settings(**settings):
        status = backup_readiness_status()
    assert status["restore"] == "missing"
    assert status["overall"] == "degraded"

    stale = _remote_restore(
        full,
        "prefix/ba.dump",
        verified_at=timezone.now() - timedelta(hours=49),
    )
    with override_settings(**settings):
        status = backup_readiness_status()
    assert status["restore"] == "stale"
    assert status["overall"] == "degraded"

    BackupRun.objects.filter(pk=stale.pk).update(verified_at=None)
    with override_settings(**settings):
        status = backup_readiness_status()
    assert status["restore"] == "missing"
    assert status["overall"] == "degraded"


@pytest.mark.django_db
def test_local_only_restore_verification_remains_accepted(tmp_path: Path) -> None:
    artifact = tmp_path / "ba.dump"
    artifact.write_bytes(b"local-artifact")
    full = BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_SUCCESS,
        file_path=str(artifact),
        size_bytes=artifact.stat().st_size,
        sha256=_sha256(artifact),
        meta={"encrypted": False},
    )
    BackupRun.objects.create(
        type=BackupRun.TYPE_RESTORE_CHECK,
        status=BackupRun.STATUS_SUCCESS,
        verified_at=timezone.now(),
        meta={"backup_run_id": str(full.id), "restore_source": "local"},
    )

    with override_settings(
        BACKUP_UPLOAD_REQUIRED=False,
        BACKUP_ENCRYPTION_REQUIRED=False,
        BACKUP_TARGET_URI="",
        BACKUP_REQUIRE_RESTORE_VERIFICATION=True,
        BACKUP_VERIFY_MAX_AGE_HOURS=48,
    ):
        status = backup_readiness_status()

    assert status["restore"] == "ok"
    assert status["overall"] == "ok"


def test_remote_download_missing_object_fails(tmp_path: Path) -> None:
    target = S3BackupTarget("s3://bucket/prefix", client=_Client(exists=False))

    with pytest.raises(BackupRemoteError):
        target.download("missing", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.django_db
def test_upload_size_mismatch_leaves_previous_copy_and_no_success(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("apps.crm.services.backup.subprocess.run", _fake_dump)
    previous = tmp_path / "confirmed.dump"
    previous.write_bytes(b"previous")

    class BadTarget:
        def upload(self, path: Path, key: str):
            from apps.crm.services.backup_remote import RemoteObject

            return RemoteObject(
                uri=f"s3://bucket/prefix/{key}",
                bucket="bucket",
                key=f"prefix/{key}",
                size_bytes=path.stat().st_size + 1,
                sha256=sha256_file(path),
                checksum_verified=True,
            )

    with override_settings(**_plain_settings()):
        run = run_full_backup(tmp_path, remote_target=BadTarget())

    assert run.status == BackupRun.STATUS_FAILED
    assert previous.read_bytes() == b"previous"
    assert run.remote_uri == ""


@pytest.mark.django_db
def test_restore_truncated_archive_is_rejected_before_database_work(
    monkeypatch, tmp_path: Path
) -> None:
    from apps.crm.services.backup import run_restore

    config = connection.settings_dict
    if not str(config.get("HOST", "")).strip():
        pytest.skip("needs a real PostgreSQL test database")
    backup = tmp_path / "ba-truncated.dump"
    backup.write_bytes(b"not-a-postgres-custom-archive")
    full = BackupRun.objects.create(
        type=BackupRun.TYPE_FULL,
        status=BackupRun.STATUS_SUCCESS,
        file_path=str(backup),
        size_bytes=backup.stat().st_size,
        sha256=_sha256(backup),
        meta={"encrypted": False},
    )
    target_db = f"ba_truncated_{__import__('uuid').uuid4().hex[:8]}"

    with override_settings(BACKUP_UPLOAD_REQUIRED=False, BACKUP_ENCRYPTION_REQUIRED=False):
        run = run_restore(target_db=target_db)

    assert run.status == BackupRun.STATUS_FAILED
    assert "Архив" in run.error_message
    assert str(full.id) == run.meta.get("backup_run_id")
