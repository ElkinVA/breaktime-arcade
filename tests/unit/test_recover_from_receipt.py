"""Offline recovery must not depend on ORM access or trust S3 for the expected digest."""

import json
import os
from io import StringIO
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.crm.management.commands import recover_from_receipt as recovery

RUN = "019a2361-3ca4-716c-a8ff-5b39a1763ffd"
NAME = "ba_receipt_test"


@pytest.fixture
def journal(settings, tmp_path, monkeypatch):
    settings.BACKUP_TARGET_URI = "s3://drill/daily"
    settings.BACKUP_KEY_ID = "drill-key"
    settings.BACKUP_PASSPHRASE = "not-a-real-passphrase"
    settings.BACKUP_PASSPHRASE_FILE = ""
    record = {
        "bucket": "drill",
        "key": f"daily/ba-20261216T000000Z-{RUN}.dump.enc",
        "run_id": RUN,
        "finished_at": "2026-12-16T00:01:00+00:00",
        "size_bytes": 123,
        "sha256": "a" * 64,
        "plaintext_sha256": "b" * 64,
        "format_version": 1,
        "key_id": "drill-key",
    }
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(record))
    download = Mock()
    monkeypatch.setattr(recovery.S3BackupTarget, "download", download)
    return path, record, download


@pytest.mark.parametrize(
    "change",
    [
        {"bucket": "other"},
        {"key": f"other/ba-20261216T000000Z-{RUN}.dump.enc"},
        {"key": f"daily/../ba-20261216T000000Z-{RUN}.dump.enc"},
        {"run_id": "019a2361-3ca4-716c-a8ff-5b39a1763ffe"},
        {"finished_at": "2026-12-16"},
        {"finished_at": None},
        {"size_bytes": 0},
        {"size_bytes": True},
        {"format_version": True},
        {"format_version": 0},
        {"sha256": "A" * 64},
        {"plaintext_sha256": "b" * 63},
        {"key_id": "another-key"},
        {"endpoint": "untrusted"},
    ],
)
def test_invalid_receipt_stops_before_download(journal, change):
    path, record, download = journal
    path.write_text(json.dumps(record | change))
    with pytest.raises(CommandError, match="квитанции"):
        call_command("recover_from_receipt", str(path), target_db=NAME)
    download.assert_not_called()


def test_duplicate_oversized_and_non_regular_receipts(journal):
    path, record, download = journal
    link = path.with_suffix(".link")
    link.symlink_to(path)
    fifo = path.with_suffix(".pipe")
    os.mkfifo(fifo)
    for invalid in [link, fifo]:
        with pytest.raises(CommandError):
            call_command("recover_from_receipt", str(invalid), target_db=NAME)
    for prefix in ['{"size_bytes":123,', " " * 17000 + "{"]:
        path.write_text(prefix + json.dumps(record)[1:])
        with pytest.raises(CommandError):
            call_command("recover_from_receipt", str(path), target_db=NAME)
    download.assert_not_called()


@pytest.mark.parametrize(
    "name", ["postgres", "template0", "ba_restore_check", "not-valid", "a" * 64]
)
def test_reserved_or_invalid_database_refused(journal, name):
    path, _, download = journal
    with pytest.raises(CommandError):
        call_command("recover_from_receipt", str(path), target_db=name)
    download.assert_not_called()


def test_plaintext_digest_mismatch_stops_before_postgres(journal, monkeypatch):
    path, record, download = journal
    monkeypatch.setattr(recovery, "decrypt_file", Mock())
    monkeypatch.setattr(recovery, "sha256_file", lambda _: "c" * 64)
    pg = Mock()
    monkeypatch.setattr(recovery.backup, "_validate_restore_archive", pg)
    output = StringIO()
    with pytest.raises(CommandError, match="расшифровка") as exc:
        call_command(
            "recover_from_receipt", str(path), target_db=NAME, version_id="v1", stdout=output
        )
    assert not output.getvalue() and "not-a-real-passphrase" not in str(exc.value)
    pg.assert_not_called()
    remote_key, destination = download.call_args.args
    assert remote_key == record["key"]
    assert download.call_args.kwargs == {
        "expected_size": 123,
        "expected_sha256": record["sha256"],
        "version_id": "v1",
    }
    assert not destination.parent.exists()


@pytest.mark.parametrize("version", [None, False, "null", "", "v\n1", "z" * 1025])
def test_invalid_version_never_falls_back_to_latest(journal, version):
    path, record, download = journal
    path.write_text(json.dumps(record | {"version_id": version}))
    with pytest.raises(CommandError, match="квитанции"):
        call_command("recover_from_receipt", str(path), target_db=NAME)
    download.assert_not_called()


def test_version_override_cannot_redirect_a_receipt(journal):
    path, record, download = journal
    path.write_text(json.dumps(record | {"version_id": "trusted"}))
    with pytest.raises(CommandError, match="квитанции"):
        call_command("recover_from_receipt", str(path), target_db=NAME, version_id="other")
    download.assert_not_called()
