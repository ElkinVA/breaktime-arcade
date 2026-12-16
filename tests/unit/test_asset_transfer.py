"""Receipt conflicts, retention, version pinning, and UTC boundaries."""

import hashlib
import io
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from apps.crm.services.asset_snapshot import SnapshotError
from apps.crm.services.asset_transfer import AssetTransfer, _publish, _read, due_day
from apps.crm.services.backup_remote import BackupRemoteError


def test_deadline_year_boundary():
    deadline = datetime(2027, 1, 1, 6, tzinfo=UTC)
    assert due_day(deadline) == deadline.date()
    assert due_day(deadline - timedelta(microseconds=1)).isoformat() == "2026-12-31"


def test_journal_never_overwritten(tmp_path):
    receipt = tmp_path / "day.json"
    _publish(receipt, {"first": 1})
    with pytest.raises(FileExistsError):
        _publish(receipt, {"second": 2})
    assert json.loads(receipt.read_bytes()) == {"first": 1}


def test_wrong_or_missing_journal(tmp_path):
    client = Mock()
    target = AssetTransfer("s3://daily/games", client=client)
    with pytest.raises(FileNotFoundError):
        target.recover(tmp_path, datetime.now(UTC).date())
    (tmp_path / ".skipster-assets").write_text("s3://another")
    with pytest.raises(SnapshotError):
        target.recover(tmp_path, datetime.now(UTC).date())
    assert not client.mock_calls


@pytest.mark.parametrize("delta", [-1, 1])
def test_reject_stale_or_future_receipt(tmp_path, delta):
    now = datetime.now(UTC)
    receipt = tmp_path / "receipt"
    receipt.write_text(
        json.dumps(
            {"created_at": (now + timedelta(days=delta)).isoformat(), "size": 4, "sha256": "a" * 64}
        )
    )
    with pytest.raises(SnapshotError):
        _read(receipt, now.date())


@pytest.mark.parametrize(
    "listing",
    [
        {"IsTruncated": True},
        {"IsTruncated": False, "Versions": [{"Key": "k", "VersionId": "null"}]},
        {
            "IsTruncated": False,
            "Versions": [{"Key": "k", "VersionId": "v1"}, {"Key": "k", "VersionId": "v2"}],
        },
        {"IsTruncated": False, "DeleteMarkers": [{"Key": "k"}]},
    ],
)
def test_ambiguous_objects_fail_closed(listing):
    client = Mock()
    client.list_object_versions.return_value = listing
    with pytest.raises(BackupRemoteError):
        AssetTransfer("s3://daily", client=client)._version("k")


@pytest.mark.parametrize(
    ("version", "mode", "days"),
    [("v", "GOVERNANCE", 30), ("v", "COMPLIANCE", 29), ("other", "COMPLIANCE", 31)],
)
def test_bad_protection_refused(version, mode, days):
    client = Mock()
    now = datetime.now(UTC)
    client.head_object.return_value = {"VersionId": version, "LastModified": now}
    client.get_object_retention.return_value = {
        "Retention": {"Mode": mode, "RetainUntilDate": now + timedelta(days=days)}
    }
    with pytest.raises(BackupRemoteError):
        AssetTransfer("s3://daily", client=client)._locked("k", "v")


def test_checksum_fallback_keeps_pin_and_rejects_silent_substitution(tmp_path):
    client = Mock()
    error = RuntimeError()
    error.response = {"Error": {"Code": "NotImplemented"}}
    body = io.BytesIO(b"data")
    client.get_object.side_effect = [error, {"Body": body, "VersionId": "latest"}]
    with pytest.raises(BackupRemoteError):
        AssetTransfer("s3://daily", client=client).download(
            "k",
            tmp_path / "out",
            version_id="old",
            expected_sha256=hashlib.sha256(b"data").hexdigest(),
        )
    assert body.closed and not (tmp_path / "out").exists()
    assert [call.kwargs["VersionId"] for call in client.get_object.call_args_list] == ["old", "old"]
