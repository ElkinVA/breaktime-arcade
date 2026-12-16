"""Concurrent runtime publication must adopt an identical bundle (§5.5)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from apps.pipeline.services.artifacts import (
    ArtifactError,
    published_runtime_valid,
    runtime_hash_for,
    store_runtime,
    tree_hashes,
)


def _bundle(root: Path, body: str) -> Path:
    bundle = root / "bundle"
    bundle.mkdir(parents=True)
    (bundle / "index.html").write_text(body, encoding="utf-8")
    return bundle


def test_store_runtime_reuses_identical_concurrent_bundle(tmp_path: Path) -> None:
    staging = _bundle(tmp_path, "<html>one</html>")
    runtime_hash = runtime_hash_for(tree_hashes(staging))
    target = store_runtime(tmp_path / "runtime", runtime_hash, staging)

    second_staging = _bundle(tmp_path / "second", "<html>one</html>")
    again = store_runtime(tmp_path / "runtime", runtime_hash, second_staging)

    assert again == target
    assert (target / "index.html").read_text(encoding="utf-8") == "<html>one</html>"


def test_store_runtime_adopts_bundle_published_during_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    staging = _bundle(tmp_path, "<html>one</html>")
    runtime_hash = runtime_hash_for(tree_hashes(staging))
    real_rename = Path.rename

    def racing_rename(self: Path, target: Path) -> None:
        if self.name.startswith(".ba-runtime-"):
            shutil.copytree(self, target)
            raise FileExistsError("concurrent publisher won")
        real_rename(self, target)

    monkeypatch.setattr(Path, "rename", racing_rename)

    target = store_runtime(tmp_path / "runtime", runtime_hash, staging)

    assert (target / "index.html").read_text(encoding="utf-8") == "<html>one</html>"
    assert runtime_hash_for(tree_hashes(target)) == runtime_hash


def test_store_runtime_rejects_staged_hash_mismatch(tmp_path: Path) -> None:
    staging = _bundle(tmp_path, "<html>one</html>")
    expected = runtime_hash_for(tree_hashes(_bundle(tmp_path / "expected", "<html>other</html>")))

    with pytest.raises(ArtifactError) as exc:
        store_runtime(tmp_path / "runtime", expected, staging)
    assert exc.value.code == "X_ARTIFACT_CONFLICT"
    assert not (tmp_path / "runtime" / expected).exists()


def test_store_runtime_rejects_conflicting_existing_bundle(tmp_path: Path) -> None:
    staging = _bundle(tmp_path, "<html>one</html>")
    runtime_hash = runtime_hash_for(tree_hashes(staging))
    target = store_runtime(tmp_path / "runtime", runtime_hash, staging)
    (target / "index.html").write_text("<html>tampered</html>", encoding="utf-8")

    other = _bundle(tmp_path / "other", "<html>one</html>")

    with pytest.raises(ArtifactError) as exc:
        store_runtime(tmp_path / "runtime", runtime_hash, other)
    assert exc.value.code == "X_ARTIFACT_CONFLICT"


@pytest.mark.parametrize("restricted", ["host", "bundle", "folder", "asset"])
def test_rollback_rejects_private_modes_even_with_valid_hash(tmp_path: Path, restricted: str):
    root = tmp_path / "public"
    staging = _bundle(tmp_path, "<html>test</html>")
    (staging / "js").mkdir()
    (staging / "js" / "game.js").write_text("1")
    digest = runtime_hash_for(tree_hashes(staging))
    target = store_runtime(root, digest, staging, host_label="game")
    assert published_runtime_valid(root, "game", digest, "index.html")
    assert not published_runtime_valid(root, "game", digest, "missing.html")
    path = {
        "host": target.parent,
        "bundle": target,
        "folder": target / "js",
        "asset": target / "js" / "game.js",
    }[restricted]
    path.chmod(0o700 if path.is_dir() else 0o600)
    assert runtime_hash_for(tree_hashes(target)) == digest
    assert not published_runtime_valid(root, "game", digest, "index.html")
