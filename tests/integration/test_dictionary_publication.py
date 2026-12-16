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


def test_dictionary_revision_tracks_latest_i18n_migration():
    from django.db.migrations.loader import MigrationLoader

    from apps.i18n.services.dictionary import DICTIONARY_REVISION

    # A new data migration must use a distinct payload even when Redis was
    # offline during migrate. The old application can still be draining.
    assert MigrationLoader(None).graph.leaf_nodes("i18n") == [("i18n", DICTIONARY_REVISION)]
    assert DICTIONARY_REVISION in CACHE_KEY


@pytest.mark.parametrize("backend", ["redis", "local"])
def test_warm_dictionary_from_previous_release_is_ignored(
    backend, settings, django_assert_num_queries
):
    from apps.i18n.services.dictionary import GENERATION_KEY, cached_dictionaries

    if backend == "local":
        settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    entry = TranslationEntry.objects.select_related("language").get(
        language__code="ru", namespace="catalog", key="zoom_image"
    )
    language = entry.language
    previous_key = "i18n:dictionary:v4:ru"
    generation = GENERATION_KEY.format(code="ru")
    invalidate_language(language)
    cache.set(generation, "shared")
    cache.set(previous_key, ("shared", {"catalog": {"play": "Играть"}}))
    try:
        assert cached_dictionaries(["ru"]) == {}
        with django_assert_num_queries(1):
            current = get_dictionary(language)
        assert current["catalog"]["zoom_image"] == entry.value
        # The old process can finish a read and write its own payload later.
        cache.set(previous_key, ("shared", {"catalog": {"play": "Старая подпись"}}))
        with django_assert_num_queries(0):
            assert get_dictionary(language) == current
        # Publishing a correction from either release invalidates both.
        cache.delete_many([previous_key, generation])
        assert cached_dictionaries(["ru"]) == {}
        cache.set(previous_key, ("shared", {}))
        invalidate_language(language)
        assert cache.get(previous_key) is None
        assert cache.get(generation) is None
    finally:
        invalidate_language(language)
        cache.delete(previous_key)
