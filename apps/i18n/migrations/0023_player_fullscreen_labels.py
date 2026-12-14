"""Player controls in all six portal languages."""

from django.db import migrations

LABELS = {
    "en": ("Enter fullscreen", "Exit fullscreen", "Try again"),
    "de": ("Vollbildmodus", "Vollbildmodus beenden", "Erneut versuchen"),
    "nl": ("Volledig scherm", "Volledig scherm afsluiten", "Opnieuw proberen"),
    "ru": ("На весь экран", "Выйти из полноэкранного режима", "Попробовать снова"),
    "fr": ("Plein écran", "Quitter le plein écran", "Réessayer"),
    "es": ("Pantalla completa", "Salir de pantalla completa", "Volver a intentarlo"),
}


def seed_labels(apps, schema_editor):
    alias = schema_editor.connection.alias
    languages = apps.get_model("i18n", "Language").objects.using(alias)
    entries = apps.get_model("i18n", "TranslationEntry").objects.using(alias)
    for language in languages.filter(code__in=LABELS):
        enter, leave, retry = LABELS[language.code]
        for key, value in (
            ("fullscreen", enter),
            ("exit_fullscreen", leave),
            ("retry_start", retry),
        ):
            entries.get_or_create(
                language=language,
                namespace="gameplay",
                key=key,
                defaults={"value": value, "status": "published", "is_machine_translated": False},
            )


class Migration(migrations.Migration):
    dependencies = [("i18n", "0022_seed_hidden_result_strings")]
    # The previous player ignores these keys. Preserve any administrator edits.
    operations = [migrations.RunPython(seed_labels, migrations.RunPython.noop)]
