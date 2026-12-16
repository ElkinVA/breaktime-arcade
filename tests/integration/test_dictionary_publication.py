"""Reproduce an old reader completing after a translation is published."""

import pytest
from django.core.cache import cache, caches

from apps.content.services.localization import update_translation
from apps.i18n.models import TranslationEntry
from apps.i18n.services.dictionary import CACHE_KEY, get_dictionary, invalidate_language

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("backend", ["redis", "local"])
@pytest.mark.parametrize("warm_new", [False, True])
def test_prepublication_read_cannot_repopulate_stale_dictionary(
    backend, warm_new, settings, monkeypatch, django_capture_on_commit_callbacks
):
    if backend == "local":
        settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    contact = TranslationEntry.objects.select_related("language").get(
        language__code="en", namespace="footer", key="email"
    )
    language = contact.language
    previous = contact.value
    updated = "published@skipster.games"
    invalidate_language(language)
    original_set = cache.set
    published = False

    def publish_before_store(key, *args, **kwargs):
        nonlocal published
        if key == CACHE_KEY.format(code="en") and not published:
            published = True
            with django_capture_on_commit_callbacks(execute=True):
                result = update_translation(
                    contact, value=updated, status="published", is_machine_translated=False
                )
                assert result.ok
            if warm_new:
                assert get_dictionary(language)["footer"]["email"] == updated
        return original_set(key, *args, **kwargs)

    monkeypatch.setattr(caches["default"], "set", publish_before_store)
    try:
        assert get_dictionary(language)["footer"]["email"] == previous
        assert published
        assert get_dictionary(language)["footer"]["email"] == updated
    finally:
        invalidate_language(language)


@pytest.mark.parametrize("evict", ["payload", "generation"])
def test_partial_eviction_ignores_unpaired_dictionary(evict, django_assert_num_queries):
    from apps.i18n.services.dictionary import GENERATION_KEY, cached_dictionaries

    language = (
        TranslationEntry.objects.select_related("language")
        .get(language__code="en", namespace="footer", key="email")
        .language
    )
    invalidate_language(language)
    try:
        expected = get_dictionary(language)
        with django_assert_num_queries(0):
            assert get_dictionary(language) == expected
        removed = (CACHE_KEY if evict == "payload" else GENERATION_KEY).format(code="en")
        cache.delete(removed)
        assert cached_dictionaries(["en"]) == {}
        assert cache.get(removed) is None
        with django_assert_num_queries(1):
            assert get_dictionary(language) == expected
        assert cached_dictionaries(["en"]) == {"en": expected}
    finally:
        invalidate_language(language)
