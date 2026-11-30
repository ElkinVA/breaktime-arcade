"""Fail-closed production backup configuration contract (§2.5).

Pure validation (no Django app imports) so it can run while settings load.
Secrets are never read into messages; only their presence/location is checked.
The secretless ZIP worker and staging opt out explicitly.
"""

from __future__ import annotations

import re
import stat
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse

KEY_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _truthy(value: object) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _passphrase_source_problem(values: Mapping[str, str]) -> str | None:
    inline = str(values.get("BACKUP_PASSPHRASE", "") or "")
    file_value = str(values.get("BACKUP_PASSPHRASE_FILE", "") or "")
    if not inline and not file_value:
        return "BACKUP_PASSPHRASE или BACKUP_PASSPHRASE_FILE обязательны"
    if file_value:
        path = Path(file_value)
        try:
            info = path.stat(follow_symlinks=False)
        except OSError:
            return "BACKUP_PASSPHRASE_FILE недоступен"
        if not stat.S_ISREG(info.st_mode):
            return "BACKUP_PASSPHRASE_FILE должен быть обычным файлом"
        if info.st_mode & 0o077:
            return "BACKUP_PASSPHRASE_FILE должен иметь права не шире 0600"
    return None


def validate_backup_configuration(values: Mapping[str, str]) -> list[str]:
    """Return a list of non-secret configuration problems."""
    problems: list[str] = []
    encryption_required = _truthy(values.get("BACKUP_ENCRYPTION_REQUIRED"))
    upload_required = _truthy(values.get("BACKUP_UPLOAD_REQUIRED"))
    if not encryption_required and not upload_required:
        return problems
    if upload_required and not encryption_required:
        problems.append("BACKUP_UPLOAD_REQUIRED requires BACKUP_ENCRYPTION_REQUIRED")

    key_id = str(values.get("BACKUP_KEY_ID", "v1") or "v1").strip()
    if not KEY_ID_PATTERN.fullmatch(key_id):
        problems.append("BACKUP_KEY_ID содержит недопустимые символы")

    source_problem = _passphrase_source_problem(values)
    if source_problem:
        problems.append(source_problem)

    if upload_required:
        uri = str(values.get("BACKUP_TARGET_URI", "") or "").strip()
        if not uri:
            problems.append("BACKUP_TARGET_URI обязателен при BACKUP_UPLOAD_REQUIRED")
        else:
            parsed = urlparse(uri)
            if parsed.scheme != "s3" or not parsed.netloc:
                problems.append("BACKUP_TARGET_URI должен иметь вид s3://bucket/prefix")
            if parsed.username or parsed.password or parsed.query or parsed.fragment:
                problems.append("BACKUP_TARGET_URI не должен содержать credentials/query")

    endpoint = str(values.get("S3_ENDPOINT", "") or "").strip()
    if endpoint and endpoint.lower().startswith("http://") and not _truthy(values.get("DEBUG")):
        problems.append("S3_ENDPOINT должен использовать HTTPS вне DEBUG")
    return problems
