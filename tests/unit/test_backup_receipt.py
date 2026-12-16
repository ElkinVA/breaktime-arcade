import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.crm.models.backup import BackupRun

pytestmark = pytest.mark.django_db


@pytest.fixture
def backup(settings):
    settings.BACKUP_TARGET_URI = "s3://drill/private"
    run = BackupRun.objects.create(
        type="full",
        status="success",
        finished_at=timezone.now(),
        sha256="a" * 64,
        size_bytes=123,
        file_path="/private/omit-me",
    )
    key = f"private/ba-20261216T000000Z-{run.id}.dump.enc"
    run.remote_uri = f"s3://drill/{key}"
    run.meta = {
        "encrypted": True,
        "format_version": 1,
        "key_id": "old-key",
        "plaintext_sha256": "b" * 64,
        "extra": "omit-me",
        "remote": {
            "uri": run.remote_uri,
            "bucket": "drill",
            "key": key,
            "checksum_verified": True,
            "size_bytes": 123,
            "sha256": run.sha256,
            "extra": "omit-me",
        },
    }
    run.save()
    return run


def test_export_minimal_receipt(backup):
    out = StringIO()
    call_command("backup_receipt", str(backup.id), stdout=out)
    assert "omit-me" not in out.getvalue()
    assert json.loads(out.getvalue()) == {
        "bucket": "drill",
        "key": backup.meta["remote"]["key"],
        "run_id": str(backup.id),
        "finished_at": backup.finished_at.isoformat(),
        "size_bytes": 123,
        "sha256": "a" * 64,
        "plaintext_sha256": "b" * 64,
        "format_version": 1,
        "key_id": "old-key",
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "failed"),
        ("type", "restore_check"),
        ("finished_at", None),
        ("meta", []),
        ("meta.encrypted", False),
        ("meta.format_version", True),
        ("meta.remote", None),
        ("meta.key_id", "bad\nkey"),
        ("meta.plaintext_sha256", "invalid"),
        ("meta.remote.checksum_verified", 1),
        ("meta.remote.size_bytes", 124),
        ("meta.remote.version_id", "null"),
        ("meta.remote.version_id", ""),
        ("meta.remote.version_id", None),
        ("meta.remote.sha256", "c" * 64),
        ("meta.remote.key", "private/other.dump.enc"),
        ("remote_uri", "s3://drill/private/object?omit-me"),
    ],
)
def test_refuse_incomplete_receipt(backup, field, value):
    if field.startswith("meta.remote."):
        backup.meta["remote"][field.split(".")[-1]] = value
    elif field.startswith("meta."):
        backup.meta[field.split(".")[-1]] = value
    else:
        setattr(backup, field, value)
    backup.save()
    out = StringIO()
    with pytest.raises(CommandError) as error:
        call_command("backup_receipt", str(backup.id), stdout=out)
    assert not out.getvalue()
    assert "omit-me" not in str(error.value)
