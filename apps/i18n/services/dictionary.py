"""Сборка словаря интерфейса для шаблонов. Кеш Redis, инвалидация по сигналу."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from django.core.cache import cache

from apps.i18n.models import Language, TranslationEntry

# Read both keys in one cache request. Never accept a dictionary from a
# previous publication, even if a slow reader stored it after invalidation.
# Data migrations bypass editorial invalidation. Scope payloads to the
# i18n migration shipped with this build, so a warm cache or a late write
# from the previous release cannot mask new labels. Keep generations shared
# so editorial updates take effect on both releases during a rolling deploy.
DICTIONARY_REVISION = "0024_catalog_gallery"
CACHE_KEY = f"i18n:dictionary:v4:{DICTIONARY_REVISION}:{{code}}"
GENERATION_KEY = "i18n:dictionary:generation:{code}"
CACHE_TTL = 3600
Dictionary = dict[str, dict[str, str]]


def cached_dictionaries(codes: list[str]) -> dict[str, Dictionary]:
    """Read valid pairs without populating the cache, also for mail preflight."""
    keys = [(code, CACHE_KEY.format(code=code), GENERATION_KEY.format(code=code)) for code in codes]
    snapshot = cache.get_many([key for _, data, generation in keys for key in (data, generation)])
    found = {}
    for code, key, generation in keys:
        pair = snapshot.get(key)
        if (
            isinstance(pair, tuple)
            and len(pair) == 2
            and isinstance(pair[0], str)
            and pair[0] == snapshot.get(generation)
            and isinstance(pair[1], dict)
        ):
            found[code] = pair[1]
    return found


def get_dictionary(language: Language) -> Dictionary:
    """Возвращает {namespace: {key: value}} для опубликованных переводов."""
    code = language.code
    cached = cached_dictionaries([code]).get(code)
    if cached is not None:
        return cached

    # Acquire the generation BEFORE querying the database. Only the payload
    # is written after the query. A delayed writer cannot restore its token.
    generation = cache.get_or_set(GENERATION_KEY.format(code=code), lambda: uuid4().hex, CACHE_TTL)
    entries = TranslationEntry.objects.filter(
        language=language,
        status=TranslationEntry.STATUS_PUBLISHED,
    ).values_list("namespace", "key", "value")

    result: dict[str, dict[str, str]] = {}
    for namespace, entry_key, value in entries:
        if value.strip():
            result.setdefault(namespace, {})[entry_key] = value

    cache.set(CACHE_KEY.format(code=code), (generation, result), CACHE_TTL)
    return result


class RequestDictionaries:
    """Load each language lazily, sharing only the raw strings for one request."""

    def __init__(self) -> None:
        self._loaded: dict[str, dict[str, dict[str, str]]] = {}

    def get(self, language: Language) -> dict[str, dict[str, str]]:
        if language.code not in self._loaded:
            self._loaded[language.code] = get_dictionary(language)
        return self._loaded[language.code]


def translate(
    namespace: str,
    key: str,
    language: Language,
    params: dict[str, Any] | None = None,
    fallback: Language | None = None,
    *,
    dictionaries: RequestDictionaries | None = None,
) -> str:
    """Перевод с резервным языком. Ключ никогда не показывается (§2.15)."""
    lookup = dictionaries.get if dictionaries is not None else get_dictionary
    dictionary = lookup(language)
    value = dictionary.get(namespace, {}).get(key)

    if value is None and fallback is not None and fallback.code != language.code:
        dictionary = lookup(fallback)
        value = dictionary.get(namespace, {}).get(key)

    if value is None:
        # Логируем отсутствие перевода, но ключ не показываем.
        return ""

    if params:
        for param_key, param_value in params.items():
            value = value.replace(f"{{{param_key}}}", str(param_value))

    return value


def invalidate_language(language: Language) -> None:
    cache.delete_many(
        [
            GENERATION_KEY.format(code=language.code),
            CACHE_KEY.format(code=language.code),
            f"i18n:dictionary:v4:{language.code}",
            f"i18n:dictionary:v3:{language.code}",
        ]
    )
