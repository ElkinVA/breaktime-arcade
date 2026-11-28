"""EN/RU labels for the public game detail and play shell."""

from django.db import migrations

STRINGS = {
    "en": {
        "catalog": {
            "back_to_catalog": "← Catalog",
            "instructions": "Instructions",
            "estimated_time": "Estimated time",
            "mobile_label": "Mobile",
            "yes": "yes",
            "no": "no",
            "default_language": "Default language",
            "published": "Published",
            "play": "Play",
            "leaderboard": "Leaderboard",
            "play_unavailable": "Play — unavailable",
        },
    },
    "ru": {
        "catalog": {
            "back_to_catalog": "← Каталог",
            "instructions": "Инструкции",
            "estimated_time": "Примерное время",
            "mobile_label": "Мобильная версия",
            "yes": "да",
            "no": "нет",
            "default_language": "Язык по умолчанию",
            "published": "Опубликовано",
            "play": "Играть",
            "leaderboard": "Таблица рекордов",
            "play_unavailable": "Игра недоступна",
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
    dependencies = [("i18n", "0018_seed_public_ru_ui_strings")]
    operations = [migrations.RunPython(seed_strings, unseed_strings)]
