"""Шаблонный тег {% ba_t "namespace.key" param=value %} (§2.15)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django import template
from django.http import HttpRequest
from django.utils.translation import get_language, pgettext

from apps.i18n.middleware import get_active_languages
from apps.i18n.services import plural_translation, translate
from apps.i18n.services.dictionary import RequestDictionaries

if TYPE_CHECKING:
    from apps.i18n.models import Language

register = template.Library()


def _dictionaries_for(request: HttpRequest) -> RequestDictionaries:
    dictionaries = getattr(request, "_ba_dictionaries", None)
    if not isinstance(dictionaries, RequestDictionaries):
        dictionaries = RequestDictionaries()
        request._ba_dictionaries = dictionaries  # type: ignore[attr-defined]
    return dictionaries


def _languages_for(request: HttpRequest) -> tuple[Language | None, Language | None]:
    """Return ``(current, fallback)`` and memoise the active-language query."""
    current_code = getattr(request, "LANGUAGE_CODE", "en")
    # Memoise per request: the tag runs once per card and must not issue a
    # language query for every rendered card.
    languages: list[Language] | None = getattr(request, "_ba_active_languages", None)
    if languages is None:
        languages = get_active_languages()
        request._ba_active_languages = languages  # type: ignore[attr-defined]
    current = next((lang for lang in languages if lang.code == current_code), None)
    fallback = next((lang for lang in languages if lang.code == "en"), None)
    return current, fallback


@register.simple_tag(takes_context=True)
def ba_t(context: dict[str, Any], full_key: str, **params: Any) -> str:
    """Перевод строки интерфейса. Ключ никогда не показывается."""
    request: HttpRequest | None = context.get("request")
    if request is None:
        return ""

    parts = full_key.split(".", 1)
    if len(parts) != 2:
        return ""
    namespace, key = parts

    current, fallback = _languages_for(request)
    if current is None:
        return ""

    dictionaries = _dictionaries_for(request)
    value = translate(
        namespace, key, current, params=params, fallback=fallback, dictionaries=dictionaries
    )
    # Only translate the stock English fallback for navigation and profile labels.
    # Never reinterpret an editor's published text in the requested language.
    if (
        full_key in _NAVIGATION_KEYS
        and current.code != "en"
        and current.code == get_language()
        and key not in dictionaries.get(current).get(namespace, {})
    ):
        return pgettext("navigation", value) if value else ""
    return value


_NAVIGATION_KEYS = frozenset(
    {
        "account.achieved_label",
        "account.best_result_label",
        "account.game_label",
        "account.hidden_result",
        "account.my_games_empty",
        "account.my_games_title",
        "account.playtime_label",
        "account.rank_label",
        "auth.login",
        "auth.logout",
        "auth.register",
        "nav.games",
        "footer.contact",
        "footer.rights",
        "footer.tagline",
        "ui.skip_to_content",
    }
)


@register.simple_tag(takes_context=True)
def ba_plural(context: dict[str, Any], full_key: str, count: Any, **params: Any) -> str:
    """CLDR-плюрализация ``<base>_one/_few/_many/_other`` для ``count``."""
    request: HttpRequest | None = context.get("request")
    if request is None:
        return ""

    parts = full_key.split(".", 1)
    if len(parts) != 2:
        return ""
    namespace, base_key = parts

    current, fallback = _languages_for(request)
    if current is None:
        return ""

    try:
        numeric_count = int(count)
    except TypeError, ValueError:
        numeric_count = 0

    return plural_translation(
        namespace,
        base_key,
        numeric_count,
        current,
        fallback=fallback,
        params=params,
        dictionaries=_dictionaries_for(request),
    )


@register.simple_tag(takes_context=True)
def ba_lang_switcher(context: dict[str, Any]) -> str:
    """HTML-разметка переключателя языков."""
    request: HttpRequest | None = context.get("request")
    if request is None:
        return ""

    languages = get_active_languages()
    current_code = getattr(request, "LANGUAGE_CODE", "en")

    items = []
    for lang in languages:
        active = "active" if lang.code == current_code else ""
        items.append(
            f'<a href="/{lang.code}/{request.path_info.lstrip("/").lstrip(current_code + "/")}" '
            f'class="lang-switcher__item {active}" lang="{lang.code}">{lang.name}</a>'
        )

    return f'<div class="lang-switcher">{"".join(items)}</div>'
