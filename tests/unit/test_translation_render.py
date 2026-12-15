"""Template translations share dictionaries only within a request."""

from types import SimpleNamespace

from apps.i18n.services import dictionary
from apps.i18n.templatetags import ba_i18n


def test_dictionary_reads_are_bounded_by_languages_per_request(monkeypatch) -> None:
    languages = [SimpleNamespace(code=code, pk=i) for i, code in enumerate(("en", "ru"))]
    monkeypatch.setattr(ba_i18n, "get_active_languages", lambda: languages)
    reads = []
    entries = {
        "ru": {"ui": {"hello": "Привет, {name}"}},
        "en": {"ui": {"bye": "Bye", "item_other": "{count} items"}},
    }

    def read(language):
        reads.append(language.code)
        return entries[language.code]

    monkeypatch.setattr(dictionary, "get_dictionary", read)
    context = {"request": SimpleNamespace(LANGUAGE_CODE="ru")}
    for name in ("A", "B"):
        assert ba_i18n.ba_t(context, "ui.hello", name=name) == f"Привет, {name}"
    assert reads == ["ru"]
    assert ba_i18n.ba_t(context, "ui.bye") == "Bye"
    assert ba_i18n.ba_plural(context, "ui.item", 3) == "3 items"
    assert ba_i18n.ba_t(context, "ui.missing") == ""
    assert reads == ["ru", "en"]

    entries["ru"] = {"ui": {"bye": "Пока"}}
    fresh = {"request": SimpleNamespace(LANGUAGE_CODE="ru")}
    assert ba_i18n.ba_t(fresh, "ui.bye") == "Пока"
    assert reads == ["ru", "en", "ru"]
