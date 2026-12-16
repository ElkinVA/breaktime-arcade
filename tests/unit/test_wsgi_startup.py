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
from unittest.mock import patch
from django.template import loader
from django.urls import reverse
from django.utils.translation import get_language, override
from django.db.backends.base.base import BaseDatabaseWrapper

def unexpected_connection(*args, **kwargs):
    raise AssertionError("worker startup must not open a database connection")

BaseDatabaseWrapper.connect = unexpected_connection
def forbid_network(event, args):
    if event == "socket.connect":
        raise AssertionError("worker startup must not access the network")

sys.addaudithook(forbid_network)
with (
    patch.object(loader, "get_template", wraps=loader.get_template) as compiled,
    patch("django.urls.reverse", wraps=reverse) as reversed_urls,
    patch("django.template.backends.django.Template.render", side_effect=AssertionError),
):
    from config.wsgi import application
compiled.assert_any_call("catalog/game_list.html")
compiled.assert_any_call("catalog/_card_grid.html")
compiled.assert_any_call("partials/footer.html")
reversed_urls.assert_any_call("catalog:game_list")
from django.conf import settings

assert callable(application)
assert settings.ROOT_URLCONF in sys.modules, "URL tree still deferred to first request"
from django.urls import resolve
assert resolve("/healthz").url_name == "healthz"
assert get_language() == settings.LANGUAGE_CODE
for code in ("en", "ru", "es", "de", "nl", "fr"):
    with override(code):
        assert reverse("catalog:game_list") == f"/{code}/games/"
        assert loader.get_template("catalog/game_list.html")
assert get_language() == settings.LANGUAGE_CODE
""",
        ],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.staging", "SENTRY_DSN": ""},
        check=True,
        timeout=60,
    )
