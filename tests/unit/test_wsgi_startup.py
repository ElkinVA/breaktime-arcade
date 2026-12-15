"""Check a fresh worker before pytest or a previous request imports the URL tree."""

import os
import subprocess
import sys
from pathlib import Path


def test_worker_loads_routes_before_first_request() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from django.db.backends.base.base import BaseDatabaseWrapper

def unexpected_connection(*args, **kwargs):
    raise AssertionError("worker startup must not open a database connection")

BaseDatabaseWrapper.connect = unexpected_connection
from config.wsgi import application
from django.conf import settings

assert callable(application)
assert settings.ROOT_URLCONF in sys.modules, "URL tree still deferred to first request"
from django.urls import resolve
assert resolve("/healthz").url_name == "healthz"
""",
        ],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.staging"},
        check=True,
        timeout=60,
    )
