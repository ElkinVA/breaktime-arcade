"""Collected modules must stay on the same protocol version across releases."""

import json
from pathlib import Path

from django.core.management import call_command
from django.templatetags.static import static
from django.test import override_settings

MODULES = {
    "player.js": ("host_protocol.js", "room_api.js"),
    "room_api.js": ("host_protocol.js",),
    "host_protocol.js": ("host_schemas.generated.js",),
    "host_schemas.generated.js": (),
}


def _collect(source: Path, target: Path, revision: str) -> dict[str, str]:
    prefix = "src/js/"
    out = source / prefix
    out.mkdir(parents=True)
    for filename in MODULES:
        data = (Path(__file__).resolve().parents[2] / "static" / prefix / filename).read_bytes()
        if filename == "host_schemas.generated.js":
            data += f"\n// revision {revision}\n".encode()
        (out / filename).write_bytes(data)

    with override_settings(
        DEBUG=False,
        STATIC_ROOT=target,
        STATIC_URL="/static/",
        STATICFILES_DIRS=[source],
        STATICFILES_FINDERS=["django.contrib.staticfiles.finders.FileSystemFinder"],
    ):
        call_command("collectstatic", interactive=False, verbosity=0)
        files = json.loads((target / "staticfiles.json").read_text())["paths"]
        assert static(prefix + "player.js") == "/static/" + files[prefix + "player.js"]
        for parent, children in MODULES.items():
            body = (target / files[prefix + parent]).read_text()
            for child in children:
                versioned = Path(files[prefix + child]).name
                assert f'from "./{versioned}"' in body
                assert f'from "./{child}"' not in body
        return {name: files[prefix + name] for name in MODULES}


def test_schema_change_versions_every_importer_and_rolls_back(tmp_path):
    volume = tmp_path / "staticfiles"
    first = _collect(tmp_path / "first", volume, "A")
    second = _collect(tmp_path / "second", volume, "B")
    assert all(first[name] != second[name] for name in MODULES)
    assert _collect(tmp_path / "rollback", volume, "A") == first
    # Active tabs may still need a file from either release.
    for name in (*first.values(), *second.values()):
        assert (volume / name).is_file()
