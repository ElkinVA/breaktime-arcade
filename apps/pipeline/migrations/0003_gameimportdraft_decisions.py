from __future__ import annotations

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("pipeline", "0002_zipextractionjob"),
    ]

    operations = [
        migrations.AddField(
            model_name="gameimportdraft",
            name="decisions",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text="Owner decisions recorded by the wizard (review/epoch)",
            ),
        ),
    ]
