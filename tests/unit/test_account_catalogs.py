"""Check source translations against the catalogs shipped without gettext tools."""

from __future__ import annotations

from gettext import GNUTranslations
from pathlib import Path
from string import Formatter

import pytest
from babel.messages.pofile import read_po
from django.conf import settings


@pytest.mark.parametrize("app", ["accounts", "catalog"])
def test_catalogs_are_consistent_and_compiled(app: str) -> None:
    root = Path(__file__).resolve().parents[2] / "apps" / app / "locale"
    source_keys = None
    for code, _name in settings.LANGUAGES:
        if code == "en":
            continue
        folder = root / code / "LC_MESSAGES"
        with (folder / "django.po").open("rb") as stream:
            catalog = read_po(stream, locale=code, abort_invalid=True)
        with (folder / "django.mo").open("rb") as stream:
            compiled = GNUTranslations(stream)
        keys = set()
        for message in catalog:
            if not message.id:
                continue
            assert message.context and not message.fuzzy
            assert isinstance(message.id, str) and isinstance(message.string, str)
            assert message.string.strip()
            keys.add((message.context, message.id))
            assert compiled.pgettext(message.context, message.id) == message.string
            assert _fields(message.id) == _fields(message.string)
            if "{portal}" in message.id:
                assert len(message.string.splitlines()) == 1
        if app == "accounts":
            assert ("account", "Log in") in keys
            assert ("footer", "Privacy Notice") in keys
        else:
            assert ("catalog", "Game language") in keys
            assert ("catalog", "Try again") in keys
        if source_keys is None:
            source_keys = keys
        assert source_keys == keys


def _fields(text: str) -> list[str]:
    return sorted(field for _, field, _, _ in Formatter().parse(text) if field is not None)
