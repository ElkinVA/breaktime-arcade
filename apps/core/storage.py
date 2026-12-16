"""Кастомное хранилище статики для совместимости с Tailwind v4.

ManifestStaticFilesStorage Django парсит CSS и пытается найти все @import
как локальные файлы. Tailwind v4 использует bare-импорт @import "tailwindcss"
(без расширения), что вызывает ValueError. Это хранилище корректно игнорирует
такие импорты, возвращая исходное имя вместо хешированного.

Норматив: BA-PLAT-4.2 §2.7, §2.20.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from django.contrib.staticfiles.storage import ManifestStaticFilesStorage
from django.core.files.storage import FileSystemStorage

logger = logging.getLogger(__name__)


class BAStaticFilesStorage(ManifestStaticFilesStorage):
    """Хранилище статики с безопасной обработкой внешних CSS-импортов."""

    # Propagate schema changes through the player's relative ES imports.
    support_js_module_import_aggregation = True

    def url(self, name: str | None, force: bool = False) -> str:
        # Keep bare CSS imports unchanged inside post-processing. Public URLs
        # requested by templates still need STATIC_URL when the manifest is absent.
        if name is not None:
            url = str(super().url(name, force=force))
            if url != name:
                return url
        return str(FileSystemStorage.url(self, name))

    def hashed_name(
        self,
        name: str,
        content: Any | None = None,
        filename: str | None = None,
    ) -> str:
        try:
            return super().hashed_name(name, content, filename)
        except ValueError as exc:
            # Внешние импорты (например, @import "tailwindcss") не должны хешироваться.
            # Возвращаем исходное имя и логируем для диагностики.
            logger.debug(
                "Static file %s skipped hashing (external import or missing): %s",
                name,
                exc,
            )
            return name

    def _url(
        self,
        hashed_name_func: Any,
        name: str,
        force: bool = False,
        hashed_files: dict[str, str] | None = None,
    ) -> str:
        try:
            return str(
                super()._url(hashed_name_func, name, force, hashed_files)  # type: ignore[misc]
            )
        except ValueError:
            # Fallback для ссылок из CSS, указывающих на внешние ресурсы.
            return name


class CandidateAssetStorage(FileSystemStorage):
    """Private storage for immutable candidate assets.

    The empty ``base_url`` intentionally prevents accidental absolute public
    media URLs; CRM serves candidate assets only through the authorized
    candidate runtime/preview transport.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("base_url", None)
        super().__init__(*args, **kwargs)

    @property
    def base_location(self) -> Any:
        from django.conf import settings

        return settings.ZIP_CANDIDATE_ASSET_ROOT

    @property
    def location(self) -> Any:
        return str(Path(self.base_location).resolve())

    @property
    def base_url(self) -> str:
        return ""
