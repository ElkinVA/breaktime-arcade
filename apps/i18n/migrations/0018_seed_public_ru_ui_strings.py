"""RU public-shell and card strings; EN card duration/mobile labels."""

from django.db import migrations

STRINGS = {
    "en": {
        "catalog": {
            "estimated_minutes": "~{count} min",
            "mobile_chip": "mobile",
        },
        "auth": {
            "logout": "Log out",
        },
    },
    "ru": {
        "auth": {
            "login": "Войти",
            "register": "Регистрация",
            "logout": "Выйти",
        },
        "home": {
            "hero_title": "Короткие игры для быстрого перерыва",
            "hero_subtitle": (
                "Играйте сразу в браузере — без загрузки и регистрации."
            ),
            "block_popular": "Популярное",
            "block_popular_empty": "Популярных игр пока нет.",
            "block_rated": "Лучшие",
            "block_rated_empty": "Высоко оценённых игр пока нет.",
            "block_new": "Новое",
            "browse_catalog": "Открыть каталог",
        },
        "catalog": {
            "rating_title": "Оценки",
            "rating_out_of": "из 5",
            "rating_empty": "Оценок пока нет.",
            "popularity_label": "Популярность (30 дней)",
            "localization_full": "Полная локализация",
            "localization_partial": "Частично: {covered} из {total}",
            "estimated_minutes": "~{count} мин",
            "mobile_chip": "моб.",
        },
        "footer": {
            "tagline": "Портал коротких браузерных мини-игр для перерыва.",
            "contact": "Контакты",
            "rights": "Все права защищены.",
        },
        "ui": {
            "previous": "Назад",
            "next": "Вперёд",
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
    dependencies = [("i18n", "0017_seed_catalog_filter_strings")]
    operations = [migrations.RunPython(seed_strings, unseed_strings)]
