"""EN/RU strings for the catalog filter bar, empty states and SEO fallback."""

from django.db import migrations

STRINGS = {
    "en": {
        "catalog": {
            "search_label": "Search",
            "search_placeholder": "Search games",
            "genre_label": "Genre",
            "all_genres": "All genres",
            "language_label": "Game language",
            "all_languages": "Any language",
            "duration_label": "Duration",
            "any_duration": "Any duration",
            "duration_short": "≤5 min",
            "duration_medium": "5–15 min",
            "duration_long": "15–30 min",
            "duration_epic": "30+ min",
            "mobile_support": "Mobile support",
            "tags_label": "Tags",
            "reset_filters": "Clear filters",
            "filter_no_results": "No games match these filters.",
            "search_min_length": "Enter at least 2 characters to search.",
            "search_no_results_no_suggestions": "No games match your search.",
        },
        "ui": {
            "pagination": "Pagination",
            "breadcrumb": "Breadcrumb",
        },
    },
    "ru": {
        "catalog": {
            "meta_description": (
                "Короткие браузерные игры для быстрого перерыва — играйте сразу, "
                "без загрузки и регистрации."
            ),
            "empty": "Каталог наполняется — игры появятся после публикации.",
            "search_no_results": (
                "Игр по запросу не найдено. Попробуйте одну из популярных игр ниже."
            ),
            "popular_suggestions": "Популярные игры",
            "search_label": "Поиск",
            "search_placeholder": "Поиск игр",
            "genre_label": "Жанр",
            "all_genres": "Все жанры",
            "language_label": "Язык игры",
            "all_languages": "Любой язык",
            "duration_label": "Длительность",
            "any_duration": "Любая длительность",
            "duration_short": "≤5 мин",
            "duration_medium": "5–15 мин",
            "duration_long": "15–30 мин",
            "duration_epic": "30+ мин",
            "mobile_support": "Поддержка мобильных",
            "tags_label": "Теги",
            "reset_filters": "Сбросить фильтры",
            "filter_no_results": "Нет игр, соответствующих фильтрам.",
            "search_min_length": "Введите минимум 2 символа для поиска.",
            "search_no_results_no_suggestions": "Игр по запросу не найдено.",
        },
        "ui": {
            "pagination": "Постраничная навигация",
            "breadcrumb": "Хлебные крошки",
        },
    },
}


def seed_strings(apps, schema_editor):
    Language = apps.get_model("i18n", "Language")
    TranslationEntry = apps.get_model("i18n", "TranslationEntry")
    for code, namespaces in STRINGS.items():
        try:
            language = Language.objects.get(code=code)
        except Language.DoesNotExist:
            continue
        for namespace, entries in namespaces.items():
            for key, value in entries.items():
                TranslationEntry.objects.update_or_create(
                    namespace=namespace,
                    key=key,
                    language=language,
                    defaults={
                        "value": value,
                        "status": "published",
                        "is_machine_translated": False,
                    },
                )


def unseed_strings(apps, schema_editor):
    TranslationEntry = apps.get_model("i18n", "TranslationEntry")
    Language = apps.get_model("i18n", "Language")
    for code, namespaces in STRINGS.items():
        try:
            language = Language.objects.get(code=code)
        except Language.DoesNotExist:
            continue
        for namespace, entries in namespaces.items():
            TranslationEntry.objects.filter(
                language=language, namespace=namespace, key__in=list(entries)
            ).delete()


class Migration(migrations.Migration):
    dependencies = [("i18n", "0016_seed_home_discovery_strings")]
    operations = [migrations.RunPython(seed_strings, unseed_strings)]
