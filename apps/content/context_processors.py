"""Template context for locale-aware public legal links."""

from __future__ import annotations

from django.http import HttpRequest

from apps.core.legal import legal_path


def _target_language(path: str) -> str:
    return path.strip("/").split("/", 1)[0]


def legal(request: HttpRequest) -> dict[str, str]:
    language = str(getattr(request, "LANGUAGE_CODE", "")).lower()
    terms_url = legal_path("terms", language)
    privacy_url = legal_path("privacy", language)
    return {
        "legal_terms_url": terms_url,
        "legal_privacy_url": privacy_url,
        "legal_terms_language": _target_language(terms_url),
        "legal_privacy_language": _target_language(privacy_url),
    }
