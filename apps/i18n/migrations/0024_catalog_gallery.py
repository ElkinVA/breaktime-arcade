"""Screenshot viewer controls."""

from django.db import migrations

KEYS = (
    "screenshots",
    "open_image",
    "prev_image",
    "next_image",
    "zoom_image",
    "close_gallery",
    "image_error",
)
LABELS = {
    "en": (
        "Screenshots",
        "View screenshot",
        "Previous screenshot",
        "Next screenshot",
        "Zoom",
        "Close",
        "Couldn’t load the screenshot.",
    ),
    "de": (
        "Screenshots",
        "Screenshot öffnen",
        "Vorheriger Screenshot",
        "Nächster Screenshot",
        "Vergrößern",
        "Schließen",
        "Screenshot konnte nicht geladen werden.",
    ),
    "nl": (
        "Schermafbeeldingen",
        "Schermafbeelding openen",
        "Vorige schermafbeelding",
        "Volgende schermafbeelding",
        "Vergroten",
        "Sluiten",
        "Laden van de schermafbeelding is mislukt.",
    ),
    "ru": (
        "Снимки игры",
        "Открыть снимок",
        "Предыдущий снимок",
        "Следующий снимок",
        "Увеличить",
        "Закрыть",
        "Не удалось загрузить снимок.",
    ),
    "fr": (
        "Captures d’écran",
        "Voir la capture",
        "Capture précédente",
        "Capture suivante",
        "Zoom",
        "Fermer",
        "Impossible de charger la capture.",
    ),
    "es": (
        "Capturas de pantalla",
        "Ver captura",
        "Captura anterior",
        "Captura siguiente",
        "Ampliar",
        "Cerrar",
        "No se pudo cargar la captura.",
    ),
}


def seed_labels(apps, schema_editor):
    alias = schema_editor.connection.alias
    languages = apps.get_model("i18n", "Language").objects.using(alias)
    entries = apps.get_model("i18n", "TranslationEntry").objects.using(alias)
    for language in languages.filter(code__in=LABELS):
        for key, value in zip(KEYS, LABELS[language.code], strict=True):
            entries.get_or_create(
                language=language,
                namespace="catalog",
                key=key,
                defaults={"value": value, "status": "published", "is_machine_translated": False},
            )


class Migration(migrations.Migration):
    dependencies = [("i18n", "0023_player_fullscreen_labels")]
    operations = [migrations.RunPython(seed_labels, migrations.RunPython.noop)]
