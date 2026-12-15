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


def test_navigation_keeps_editor_text_and_reuses_request_cache(monkeypatch) -> None:
    from django.utils.translation import override

    languages = [SimpleNamespace(code=code, pk=i) for i, code in enumerate(("en", "de"))]
    monkeypatch.setattr(ba_i18n, "get_active_languages", lambda: languages)
    reads = []
    entries = {
        "de": {"auth": {"register": "Sign up"}},
        "en": {"auth": {"login": "Log in", "logout": "Custom exit"}, "other": {"cta": "Log in"}},
    }

    def read(language):
        reads.append(language.code)
        return entries[language.code]

    monkeypatch.setattr(dictionary, "get_dictionary", read)
    context = {"request": SimpleNamespace(LANGUAGE_CODE="de")}
    with override("de"):
        assert ba_i18n.ba_t(context, "auth.register") == "Sign up"
        assert ba_i18n.ba_t(context, "auth.login") == "Anmelden"
        assert ba_i18n.ba_t(context, "auth.logout") == "Custom exit"
        assert ba_i18n.ba_t(context, "other.cta") == "Log in"
        assert ba_i18n.ba_t(context, "nav.games") == ""
    assert reads == ["de", "en"]
