import hashlib
import os
from pathlib import Path
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache

from apps.crm.models.backup import BackupRun
from apps.crm.services import backup


@pytest.fixture
def artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "cache", LocMemCache(str(uuid4()), {}))
    path = tmp_path / "copy.dump"
    path.write_bytes(b"original")
    run = BackupRun(id=uuid4(), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return run, path


def _replace(path: Path) -> None:
    info = path.stat()
    new = path.with_suffix(".new")
    new.write_bytes(b"replaced")
    os.utime(new, ns=(info.st_atime_ns, info.st_mtime_ns))
    new.replace(path)


def test_replaced_file_with_identical_size_and_mtime_is_rechecked(artifact):
    run, path = artifact
    assert backup._artifact_hash_ok(run, path)
    _replace(path)
    assert not backup._artifact_hash_ok(run, path)


def test_replacement_during_hash_is_not_accepted(artifact, monkeypatch):
    run, path = artifact
    original = backup._sha256

    def swap(p):
        digest = original(p)
        _replace(p)
        return digest

    monkeypatch.setattr(backup, "_sha256", swap)
    assert not backup._artifact_hash_ok(run, path)


def test_repeated_probes_hash_unchanged_file_once(artifact, monkeypatch):
    run, path = artifact
    calls = []
    original = backup._sha256

    def count(p):
        calls.append(p)
        return original(p)

    monkeypatch.setattr(backup, "_sha256", count)
    for _ in range(3):
        assert backup._artifact_hash_ok(run, path)
    assert calls == [path]


def test_replacement_while_waiting_for_cache_is_not_accepted(artifact, monkeypatch):
    run, path = artifact
    assert backup._artifact_hash_ok(run, path)

    def swap(_key):
        _replace(path)
        return run.sha256

    monkeypatch.setattr(backup.cache, "get", swap)
    assert not backup._artifact_hash_ok(run, path)


def test_cache_failure_still_verifies_bytes(artifact, monkeypatch):
    run, path = artifact

    def unavailable(*args):
        raise ConnectionError

    monkeypatch.setattr(backup.cache, "get", unavailable)
    monkeypatch.setattr(backup.cache, "set", unavailable)
    assert backup._artifact_hash_ok(run, path)
    _replace(path)
    assert not backup._artifact_hash_ok(run, path)
    path.unlink()
    assert not backup._artifact_hash_ok(run, path)
