"""Management commands must close PostgreSQL workers before Python finalization."""

import os
import subprocess  # noqa: S404 - exercise the CLI in its own interpreter
import sys
from pathlib import Path
from urllib.parse import quote

import pytest
from django.db import connection


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("pool", "fail"), [("1", False), ("1", True), ("0", False)])
def test_command_exit(pool, fail):
    db = connection.settings_dict
    url = (
        f"postgres://{quote(str(db['USER']), safe='')}:{quote(str(db['PASSWORD']), safe='')}"
        f"@{db['HOST']}:{db['PORT']}/{db['NAME']}"
    )
    script = (
        "from django.db import connection; "
        "from django.core.management.base import CommandError; "
        "cursor = connection.cursor(); cursor.execute('SELECT 42'); "
        "print('probe', cursor.fetchone()[0], connection.pool is not None); cursor.close()"
    )
    if fail:
        script += "; raise CommandError('expected failure')"
    result = subprocess.run(  # noqa: S603 - fixed script, isolated test database
        [sys.executable, "manage.py", "shell", "--command", script],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "DATABASE_URL": url, "DB_POOL_ENABLED": pool},
        text=True,
        capture_output=True,
        timeout=45,
    )
    assert result.returncode == int(fail), result.stderr
    assert f"probe 42 {pool == '1'}" in result.stdout
    if fail:
        assert "expected failure" in result.stderr
    assert "PythonFinalizationError" not in result.stderr
    assert "ConnectionPool.__del__" not in result.stderr


def test_exit_does_not_allocate_unused_pool():
    # A wrapper can exist without an actual connection. Invalid sizes make
    # accidental pool construction observable without contacting PostgreSQL.
    result = subprocess.run(  # noqa: S603 - fixed script
        [
            sys.executable,
            "manage.py",
            "shell",
            "--command",
            "from django.db import connection; print(connection.vendor)",
        ],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "DB_POOL_ENABLED": "1", "DB_POOL_MIN": "4", "DB_POOL_MAX": "2"},
        text=True,
        capture_output=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
    assert "postgresql" in result.stdout
