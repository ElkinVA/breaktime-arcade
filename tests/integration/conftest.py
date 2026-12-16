"""Filesystem fixtures for integration tests that construct version rows directly."""

import pytest

from apps.pipeline.services.artifacts import runtime_hash_for, store_runtime, tree_hashes


@pytest.fixture
def published_bundle(tmp_path, settings):
    root = tmp_path / "published-games"
    settings.ZIP_PUBLIC_RUNTIME_ROOT = root

    def store(host: str) -> str:
        staging = tmp_path / "build"
        staging.mkdir(parents=True)
        (staging / "index.html").write_text("<!doctype html><title>Fixture</title>")
        digest = runtime_hash_for(tree_hashes(staging))
        store_runtime(root, digest, staging, host_label=host)
        return digest

    return store
