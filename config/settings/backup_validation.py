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
# AWS S3 single-PUT limit is 5 GB decimal (not 5 GiB).
MAX_SINGLE_PUT_BYTES = 5_000_000_000


def _truthy(value: object) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


MIN_PASSPHRASE_LENGTH = 16
MAX_PASSPHRASE_LENGTH = 1024


def _passphrase_source_problem(values: Mapping[str, str]) -> str | None:
    inline = str(values.get("BACKUP_PASSPHRASE", "") or "")
    file_value = str(values.get("BACKUP_PASSPHRASE_FILE", "") or "")
    if inline and file_value:
        return "BACKUP_PASSPHRASE и BACKUP_PASSPHRASE_FILE взаимоисключающие"
    if not inline and not file_value:
        return "BACKUP_PASSPHRASE или BACKUP_PASSPHRASE_FILE обязательны"
    if inline and ("\n" in inline or "\r" in inline):
        return "BACKUP_PASSPHRASE не должен содержать перевод строки"
    if inline and not MIN_PASSPHRASE_LENGTH <= len(inline) <= MAX_PASSPHRASE_LENGTH:
        return (
            f"BACKUP_PASSPHRASE must contain {MIN_PASSPHRASE_LENGTH}.."
            f"{MAX_PASSPHRASE_LENGTH} characters"
        )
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
        if not MIN_PASSPHRASE_LENGTH <= info.st_size <= MAX_PASSPHRASE_LENGTH + 1:
            return "BACKUP_PASSPHRASE_FILE размер вне допустимого диапазона"
        try:
            sample = path.read_bytes()[: MAX_PASSPHRASE_LENGTH + 2]
        except OSError:
            return "BACKUP_PASSPHRASE_FILE недоступен"
        if b"\n" in sample.rstrip(b"\r\n") or b"\r" in sample.rstrip(b"\r\n"):
            return "BACKUP_PASSPHRASE_FILE не должен содержать перевод строки"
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

    single_put_raw = str(values.get("S3_MAX_SINGLE_PUT_BYTES", "") or "").strip()
    if single_put_raw:
        try:
            single_put = int(single_put_raw)
        except ValueError:
            problems.append("S3_MAX_SINGLE_PUT_BYTES должен быть целым числом")
        else:
            if single_put <= 0 or single_put > MAX_SINGLE_PUT_BYTES:
                problems.append(
                    f"S3_MAX_SINGLE_PUT_BYTES должен быть в диапазоне 1..{MAX_SINGLE_PUT_BYTES}"
                )

    key_id = str(values.get("BACKUP_KEY_ID", "") or "").strip()
    if not key_id:
        problems.append("BACKUP_KEY_ID обязателен")
    elif not KEY_ID_PATTERN.fullmatch(key_id):
        problems.append("BACKUP_KEY_ID содержит недопустимые символы")

    source_problem = _passphrase_source_problem(values)
    if source_problem:
        problems.append(source_problem)

    if upload_required:
        uri = str(values.get("BACKUP_TARGET_URI", "") or "").strip()
        if not uri:
            problems.append("BACKUP_TARGET_URI обязателен при BACKUP_UPLOAD_REQUIRED")
        elif "<" in uri or ">" in uri:
            problems.append("BACKUP_TARGET_URI содержит placeholder")
        else:
            parsed = urlparse(uri)
            if parsed.scheme != "s3" or not parsed.netloc:
                problems.append("BACKUP_TARGET_URI должен иметь вид s3://bucket/prefix")
            if parsed.username or parsed.password or parsed.query or parsed.fragment:
                problems.append("BACKUP_TARGET_URI не должен содержать credentials/query")

        access_key = str(values.get("S3_ACCESS_KEY", "") or "").strip()
        secret_key = str(values.get("S3_SECRET_KEY", "") or "").strip()
        if not access_key:
            problems.append("S3_ACCESS_KEY обязателен при BACKUP_UPLOAD_REQUIRED")
        elif "<" in access_key or ">" in access_key:
            problems.append("S3_ACCESS_KEY содержит placeholder")
        if not secret_key:
            problems.append("S3_SECRET_KEY обязателен при BACKUP_UPLOAD_REQUIRED")
        elif "<" in secret_key or ">" in secret_key:
            problems.append("S3_SECRET_KEY содержит placeholder")

    endpoint = str(values.get("S3_ENDPOINT", "") or "").strip()
    if upload_required and not endpoint:
        problems.append("S3_ENDPOINT обязателен при BACKUP_UPLOAD_REQUIRED")
    if endpoint and ("<" in endpoint or ">" in endpoint):
        problems.append("S3_ENDPOINT содержит placeholder")
    elif endpoint:
        parsed_endpoint = urlparse(endpoint)
        if parsed_endpoint.scheme not in {"https", "http"} or not parsed_endpoint.netloc:
            problems.append("S3_ENDPOINT должен быть абсолютным HTTPS URL")
        elif parsed_endpoint.username or parsed_endpoint.password:
            problems.append("S3_ENDPOINT не должен содержать credentials")
        elif parsed_endpoint.query or parsed_endpoint.fragment:
            problems.append("S3_ENDPOINT не должен содержать query/fragment")
        elif parsed_endpoint.scheme == "http" and not _truthy(values.get("DEBUG")):
            problems.append("S3_ENDPOINT должен использовать HTTPS вне DEBUG")
    return problems
