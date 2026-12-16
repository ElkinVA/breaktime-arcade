"""Процент покрытия переводами для языка или игры."""

from __future__ import annotations

from django.db.models import Q

from apps.i18n.models import Language, TranslationEntry


def language_coverage(language: Language) -> tuple[int, int]:
    """Базовые английские ключи и собственные строки выбранной локали."""
    entries = TranslationEntry.objects.filter(
        Q(language=language) | Q(language__code="en", status=TranslationEntry.STATUS_PUBLISHED)
    )
    total = entries.values("namespace", "key").distinct().count()
    translated = entries.filter(
        language=language, status=TranslationEntry.STATUS_PUBLISHED, value__regex=r"\S"
    ).count()
    return translated, total


def language_coverage_percent(language: Language) -> int:
    translated, total = language_coverage(language)
    if total == 0:
        return 100
    return int(translated * 100 / total)
