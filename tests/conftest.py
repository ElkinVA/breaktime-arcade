"""Общая тестовая инфраструктура.

``django_db(transaction=True)`` тесты в teardown делают flush всех таблиц.
С ``--reuse-db`` тестовая БД осталась бы без данных data-миграций (языки,
строки интерфейса), и публичные страницы отвечали бы 503. Для transaction-
тестов seed-данные всех i18n data-миграций восстанавливаются перед тестом
и после teardown.

Список seed-модулей собирается из каталога миграций, поэтому новые
*_seed_*.py подхватываются автоматически; ручной список уже один раз
разошёлся с миграциями (ARCADE-TEST-DB-SEED-001).
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import pytest
from django.db import migrations

_I18N_MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "apps" / "i18n" / "migrations"


def _is_transaction_test(item: pytest.Item | None) -> bool:
    if item is None:
        return False
    marker = item.get_closest_marker("django_db")
    return marker is not None and bool(marker.kwargs.get("transaction"))


def _i18n_seeders() -> list[Callable[[Any, Any], None]]:
    # Discover by exported seeder, not by filename. A data migration such as
    # 0021_card_experience_strings.py has no "_seed_" in its name but still
    # repopulates UI strings after a transaction=True test flushes the DB.
    paths = sorted(_I18N_MIGRATIONS_DIR.glob("[0-9]*.py"))
    if not paths:
        raise RuntimeError(f"no i18n migrations found in {_I18N_MIGRATIONS_DIR}")
    seeders: list[Callable[[Any, Any], None]] = []
    for path in paths:
        module = importlib.import_module(f"apps.i18n.migrations.{path.stem}")
        for operation in module.Migration.operations:
            if isinstance(operation, migrations.RunPython) and operation.code.__name__.startswith(
                "seed_"
            ):
                seeders.append(operation.code)
    if not seeders:
        raise RuntimeError(f"no i18n seed functions found in {_I18N_MIGRATIONS_DIR}")
    return seeders


def _reseed_i18n() -> None:
    from django.apps import apps as django_apps
    from django.db import connection

    try:
        editor = connection.schema_editor()
        for seed in _i18n_seeders():
            seed(django_apps, editor)
    finally:
        connection.close()


@pytest.fixture(autouse=True)
def _ensure_seed_data(request: pytest.FixtureRequest, django_db_blocker) -> Generator[None]:
    if _is_transaction_test(request.node):
        with django_db_blocker.unblock():
            _reseed_i18n()
    yield


@pytest.fixture(autouse=True)
def _isolated_room_throttle_telemetry() -> Generator[None]:
    """Reset the process-local room-throttle denial window between tests.

    The bounded ``room.throttle.rejected`` event is rate-limited per
    ``(scope, layer)`` window, so a denial in one test would otherwise suppress
    the event expected by the next test in the same process.
    """
    from apps.rooms.api.throttling import reset_room_throttle_telemetry

    reset_room_throttle_telemetry()
    yield
    reset_room_throttle_telemetry()


@pytest.fixture(autouse=True)
def _isolated_zip_quota_state(tmp_path: Path, settings: Any) -> None:
    """Keep quota locks/state out of the compose volume.

    In the dev-lite web container ``ZIP_QUOTA_STATE_ROOT`` points at the shared
    ``zip_quota`` volume owned by the app UID. Tests run as the developer UID,
    so using the production path would reject every extraction with
    ``X_STORAGE_QUOTA_STATE``. A per-test directory keeps the state isolated
    and writable without weakening the production check.
    """
    settings.ZIP_QUOTA_STATE_ROOT = tmp_path / "zip-quota-state"


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_teardown(
    item: pytest.Item,
    nextitem: pytest.Item | None,
) -> Generator[None]:
    yield
    # Session teardown may already have dropped the test database.
    # With --reuse-db the final flush must still be repaired for the next run.
    if not _is_transaction_test(item) or (
        nextitem is None and not item.config.getoption("reuse_db")
    ):
        return
    from pytest_django.plugin import blocking_manager_key

    blocker = item.config.stash[blocking_manager_key]
    with blocker.unblock():
        _reseed_i18n()
