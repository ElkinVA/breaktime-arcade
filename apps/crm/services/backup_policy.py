"""Read-only S3 bucket policy checks, independent of the backup writer."""

from __future__ import annotations

from typing import Any

DEFAULT_RETENTION_DAYS = 30


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _retention_ok(response: object, minimum_days: int) -> bool:
    config = _mapping(_mapping(response).get("ObjectLockConfiguration"))
    rule = _mapping(_mapping(config.get("Rule")).get("DefaultRetention"))
    if config.get("ObjectLockEnabled") != "Enabled" or rule.get("Mode") not in (
        "COMPLIANCE",
        "GOVERNANCE",
    ):
        return False
    if ("Days" in rule) == ("Years" in rule):
        return False
    if "Years" in rule:
        years = rule["Years"]
        return type(years) is int and years * 365 >= minimum_days
    days = rule["Days"]
    return type(days) is int and days >= minimum_days


def _encryption_ok(response: object) -> bool:
    rules = _mapping(_mapping(response).get("ServerSideEncryptionConfiguration")).get("Rules")
    if not isinstance(rules, list) or len(rules) != 1:
        return False
    default = _mapping(_mapping(rules[0]).get("ApplyServerSideEncryptionByDefault"))
    return default.get("SSEAlgorithm") in ("AES256", "aws:kms", "aws:kms:dsse")


def inspect_bucket(client: Any, bucket: str, minimum_days: int) -> dict[str, str]:
    """Return fixed status labels only. Provider errors may contain signed URLs."""
    if type(minimum_days) is not int or minimum_days < 1:
        raise ValueError("minimum_days must be a positive integer")
    checks = {
        "versioning": ("get_bucket_versioning", lambda r: _mapping(r).get("Status") == "Enabled"),
        "retention": ("get_object_lock_configuration", lambda r: _retention_ok(r, minimum_days)),
        "encryption": ("get_bucket_encryption", _encryption_ok),
    }
    results = {}
    for label, (method, validate) in checks.items():
        try:
            response = getattr(client, method)(Bucket=bucket)
        except Exception:
            results[label] = "unverified"
        else:
            results[label] = "ok" if validate(response) else "failed"
    return results
