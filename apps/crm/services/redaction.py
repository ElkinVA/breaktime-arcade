"""Redaction helpers for backup error text.

Secrets must never reach logs or ``BackupRun.error_message``, but a short
password (for example a two-character CI database password) must not corrupt
unrelated words: a naive ``str.replace("ba", ...)`` turns ``bad archive`` into
``[redacted]d archive``. Short secrets are therefore matched only as standalone
tokens; longer secrets keep exact substring replacement.
"""

from __future__ import annotations

import re

_SHORT_SECRET_LIMIT = 8
_REDACTED = "[redacted]"
_WORD_CHARS = r"A-Za-z0-9_"


def redact_text(text: str, secrets: list[str], *, limit: int = 2000) -> str:
    """Replace known secrets in ``text`` without corrupting ordinary words."""
    result = text
    ordered = sorted({secret for secret in secrets if secret}, key=len, reverse=True)
    for secret in ordered:
        if len(secret) < _SHORT_SECRET_LIMIT:
            pattern = re.compile(rf"(?<![{_WORD_CHARS}]){re.escape(secret)}(?![{_WORD_CHARS}])")
            result = pattern.sub(_REDACTED, result)
        else:
            result = result.replace(secret, _REDACTED)
    return result[:limit]
