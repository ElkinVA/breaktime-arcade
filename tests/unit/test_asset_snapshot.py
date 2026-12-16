"""Asset recovery must not depend on the original source or the CRM database."""

import io
import json
import shutil
import tarfile

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.crm.services import asset_snapshot as snapshot


@pytest.fixture
def trees(settings, tmp_path):
    source = tmp_path / "source"
    settings.BACKUP_KEY_ID = "asset-test"
    settings.BACKUP_PASSPHRASE = "asset-synthetic-local-test"
    settings.BACKUP_PASSPHRASE_FILE = ""
    settings.MEDIA_ROOT = source / "media"
    settings.ZIP_PIPELINE_STORAGE_ROOT = source / "pipeline"
    settings.ZIP_PUBLIC_RUNTIME_ROOT = source / "public"
    settings.ZIP_CANDIDATE_RUNTIME_ROOT = source / "private"
    settings.ZIP_CANDIDATE_ASSET_ROOT = source / "snapshot"
    roots = snapshot.roots()
    for name, root in roots.items():
        (root / "nested").mkdir(parents=True)
        (root / "nested" / "файл").write_bytes(name.encode())
    (roots["media"] / "empty").touch()
    return roots


def run(*args):
    output = io.StringIO()
    call_command("asset_snapshot", *map(str, args), stdout=output)
    assert output.getvalue().strip() == "files=6"


def test_offline_recovery_without_source(trees, tmp_path):
    sealed = tmp_path / "sealed"
    run("create", sealed)
    shutil.rmtree(tmp_path / "source")
    archive = sealed / "complete" / snapshot.ARCHIVE
    receipt = sealed / "complete" / snapshot.RECEIPT
    assert "nested" not in receipt.read_text()
    assert b"nested" not in archive.read_bytes()
    recovered = tmp_path / "recovered"
    run("restore", archive, receipt, recovered)
    for group in trees:
        assert (recovered / "complete" / group / "nested" / "файл").read_bytes() == group.encode()
    assert (recovered / "complete/media/empty").read_bytes() == b""
    with pytest.raises(CommandError):
        run("restore", archive, receipt, recovered)
    assert (recovered / "complete/media/empty").exists()


@pytest.mark.parametrize(
    "failure", ["inventory_sha256", "plaintext_sha256", "key_id", "archive", "count"]
)
def test_damaged_snapshot_stays_private(trees, tmp_path, failure):
    sealed = tmp_path / "sealed"
    run("create", sealed)
    archive = sealed / "complete" / snapshot.ARCHIVE
    receipt = sealed / "complete" / snapshot.RECEIPT
    if failure == "archive":
        archive.write_bytes(b"X" + archive.read_bytes()[1:])
    else:
        record = json.loads(receipt.read_bytes())
        record[failure] = "wrong"
        receipt.write_text(json.dumps(record))
    recovered = tmp_path / "recovered"
    with pytest.raises(CommandError):
        run("restore", archive, receipt, recovered)
    assert not recovered.exists()


@pytest.mark.parametrize(
    "failure", ["symlink", "missing", "changed", "transient", "disk", "inside"]
)
def test_no_partial_snapshot(trees, tmp_path, failure, monkeypatch):
    sealed = tmp_path / "sealed"
    if failure == "symlink":
        (trees["media"] / "link").symlink_to(trees["private"])
    elif failure == "missing":
        shutil.rmtree(trees["media"])
    elif failure == "inside":
        sealed = trees["media"] / "output"
    else:
        original = snapshot._write

        def interrupt(*args):
            if failure == "transient":
                file = trees["media"] / "nested" / "файл"
                file.write_bytes(b"other")
                original(*args)
                file.write_bytes(b"media")
                return
            original(*args)
            if failure == "disk":
                raise OSError("write failed")
            (trees["media"] / "empty").write_bytes(b"changed")

        monkeypatch.setattr(snapshot, "_write", interrupt)
    with pytest.raises(CommandError):
        run("create", sealed)
    assert not sealed.exists()


@pytest.mark.parametrize(
    "name", ["../file", "media/../out", "/media/file", "other/file", "media//file", "media/./a"]
)
def test_only_canonical_group_paths(name):
    with pytest.raises(snapshot.SnapshotError):
        snapshot._name(name)


@pytest.mark.parametrize(
    "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.REGTYPE]
)
def test_special_or_duplicate_entry_rejected(tmp_path, kind):
    raw = tmp_path / "test.tar"
    with tarfile.open(raw, "x:") as archive:
        entry = tarfile.TarInfo("public/test")
        archive.addfile(entry)
        entry.type = kind
        archive.addfile(entry)
    with pytest.raises((snapshot.SnapshotError, FileExistsError)):
        snapshot._unpack(raw, tmp_path)
