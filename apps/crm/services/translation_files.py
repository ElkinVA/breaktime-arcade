"""Portable UI translations. Imports only add missing drafts, never publish."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import QuerySet

from apps.accounts.models import User
from apps.content.services.localization import TranslationValidationError, validate_value
from apps.i18n.models import Language, TranslationEntry
from apps.i18n.services.plural import plural_source_keys

FIELDS = ("namespace", "key", "language", "value", "status", "is_machine_translated")
MAX_SIZE = 2 * 1024 * 1024
MAX_ROWS = 1000


class TranslationFileError(ValueError):
    """An editor-facing file validation error."""


def _escape(value: str) -> str:
    if value.startswith(("'", "\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _unescape(value: str) -> str:
    if value.startswith("'") and _escape(value[1:]) == value:
        return value[1:]
    return value


def export_entries(
    entries: QuerySet[TranslationEntry], fmt: str, *, target: str | None = None
) -> str:
    rows = [
        dict(zip(FIELDS, row, strict=True))
        for row in entries.values_list(
            "namespace", "key", "language__code", "value", "status", "is_machine_translated"
        )
    ]
    if target:
        for row in rows:
            row.update(language=target, status="draft", is_machine_translated=False)
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(FIELDS)
    for row in rows:
        writer.writerow(
            [_escape(v) if isinstance(v, str) else str(v).lower() for v in row.values()]
        )
    return stream.getvalue()


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def read_rows(upload: UploadedFile[Any]) -> list[dict[str, Any]]:
    if not upload.name or not upload.name.lower().endswith((".csv", ".json")):
        raise TranslationFileError("Выберите файл CSV или JSON.")
    if upload.size is None or upload.size > MAX_SIZE:
        raise TranslationFileError("Размер файла не должен превышать 2 МиБ.")
    try:
        text = upload.read().decode("utf-8-sig")
        if upload.name.lower().endswith(".json"):
            rows = json.loads(text, object_pairs_hook=_unique_fields)
        else:
            reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
            if not reader.fieldnames or sorted(reader.fieldnames) != sorted(FIELDS):
                raise ValueError
            rows = []
            for item in reader:
                if len(rows) >= MAX_ROWS or None in item or None in item.values():
                    raise ValueError
                row: dict[str, Any] = {k: _unescape(v) for k, v in item.items()}
                row["is_machine_translated"] = {"true": True, "false": False}[
                    row["is_machine_translated"]
                ]
                rows.append(row)
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
            raise ValueError
        for item in rows:
            if not isinstance(item, dict) or set(item) != set(FIELDS):
                raise ValueError
            for key in FIELDS[:-1]:
                if not isinstance(item[key], str) or "\x00" in item[key]:
                    raise ValueError
                item[key].encode("utf-8")
            if not isinstance(item["is_machine_translated"], bool) or item["status"] != "draft":
                raise ValueError
    except (ValueError, KeyError, csv.Error, RecursionError) as exc:
        raise TranslationFileError(
            "Нужен файл UTF-8 со статусом draft для всех строк. Допускается 1–1000 строк."
        ) from exc
    return rows


@transaction.atomic
def import_drafts(rows: list[dict[str, Any]], actor: User) -> int:
    languages = {
        lang.code: lang for lang in Language.objects.filter(is_active=True).exclude(code="en")
    }
    sources = {
        (entry.namespace, entry.key): entry.value
        for entry in TranslationEntry.objects.select_for_update(of=("self",))
        .filter(
            language__code="en",
            status=TranslationEntry.STATUS_PUBLISHED,
            namespace__in={row["namespace"] for row in rows},
        )
        .order_by("pk")
    }
    drafts = []
    seen = set()
    for i, row in enumerate(rows, 1):
        ns, key, code = row["namespace"], row["key"], row["language"]
        source = sources.get((ns, key))
        if source is None and code in languages:
            pair = plural_source_keys(key, code)
            if pair and (ns, pair[0]) in sources:
                source = sources.get((ns, pair[1]))
        if source is None or code not in languages:
            raise TranslationFileError(
                f"Запись {i}. Проверьте язык перевода и опубликованный английский ключ."
            )
        if (ns, key, code) in seen:
            raise TranslationFileError(f"Запись {i}. Повтор ключа для того же языка.")
        seen.add((ns, key, code))
        try:
            validate_value(row["value"], source_value=source)
        except TranslationValidationError as exc:
            raise TranslationFileError(f"Запись {i}. {exc.message}") from exc
        drafts.append(
            TranslationEntry(
                namespace=ns,
                key=key,
                language=languages[code],
                value=row["value"],
                status=TranslationEntry.STATUS_DRAFT,
                is_machine_translated=row["is_machine_translated"],
                updated_by=actor,
            )
        )
    # A unique constraint also covers a competing editor inserting the same key.
    TranslationEntry.objects.bulk_create(drafts, batch_size=200)
    return len(drafts)
