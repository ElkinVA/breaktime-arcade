"""Regression: transaction-test reseeding must discover every i18n data migration."""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def _conftest() -> ModuleType:
    path = ROOT / "tests" / "conftest.py"
    spec = importlib.util.spec_from_file_location("ba_tests_conftest", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_i18n_seed_discovery_includes_card_experience_migration() -> None:
    seeders = _conftest()._i18n_seeders()
    modules = {getattr(seed, "__module__", "") for seed in seeders}

    assert "apps.i18n.migrations.0021_card_experience_strings" in modules
    card_seed = importlib.import_module("apps.i18n.migrations.0021_card_experience_strings")
    assert card_seed.seed_strings in seeders


def test_i18n_seed_discovery_is_not_filename_prefix_based() -> None:
    seeders = _conftest()._i18n_seeders()
    names = {getattr(seed, "__module__", "") for seed in seeders}

    assert any("0021_card_experience_strings" in name for name in names)
    assert len(seeders) == len(set(seeders))


def test_player_labels_are_restored_after_transaction_flush() -> None:
    labels = importlib.import_module("apps.i18n.migrations.0023_player_fullscreen_labels")
    assert labels.seed_labels in _conftest()._i18n_seeders()
