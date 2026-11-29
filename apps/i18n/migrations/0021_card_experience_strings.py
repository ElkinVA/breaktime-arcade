"""Card experience strings: approved duration intervals and cover fallback.

BA-PLAT §2.8 duration buckets are half-open: ≤5, >5–15, >15–30, >30 minutes.
The previous labels overlapped at 5/15/30 while the query buckets were already
inclusive integer ranges, so only the visible labels change here.
"""

from django.db import migrations

STRINGS = {
    "en": {
        "catalog": {
            "duration_short": "≤5 min",
            "duration_medium": ">5–15 min",
            "duration_long": ">15–30 min",
            "duration_epic": ">30 min",
            "cover_placeholder": "Cover not available",
        },
    },
    "ru": {
        "catalog": {
            "duration_short": "≤5 мин",
            "duration_medium": ">5–15 мин",
            "duration_long": ">15–30 мин",
            "duration_epic": ">30 мин",
            "cover_placeholder": "Обложка недоступна",
        },
    },
}

PREVIOUS = {
    "en": {
        "catalog": {
            "duration_short": "≤5 min",
            "duration_medium": "5–15 min",
            "duration_long": "15–30 min",
            "duration_epic": "30+ min",
        },
    },
    "ru": {
        "catalog": {
            "duration_short": "≤5 мин",
            "duration_medium": "5–15 мин",
            "duration_long": "15–30 мин",
            "duration_epic": "30+ мин",
        },
    },
}


def _apply(apps, values, *, remove_missing: bool) -> None:
    Language = apps.get_model("i18n", "Language")
    TranslationEntry = apps.get_model("i18n", "TranslationEntry")
    for code, namespaces in values.items():
        try:
            language = Language.objects.get(code=code)
        except Language.DoesNotExist:
            continue
        for namespace, entries in namespaces.items():
            for key, value in entries.items():
                if remove_missing and key == "cover_placeholder":
                    TranslationEntry.objects.filter(
                        language=language, namespace=namespace, key=key
                    ).delete()
                    continue
                TranslationEntry.objects.update_or_create(
                    language=language,
                    namespace=namespace,
                    key=key,
                    defaults={
                        "value": value,
                        "status": "published",
                        "is_machine_translated": False,
                    },
                )


def seed_strings(apps, schema_editor):
    _apply(apps, STRINGS, remove_missing=False)


def unseed_strings(apps, schema_editor):
    _apply(apps, PREVIOUS, remove_missing=True)


class Migration(migrations.Migration):
    dependencies = [("i18n", "0020_seed_ru_public_strings")]
    operations = [migrations.RunPython(seed_strings, unseed_strings)]
