"""Audit Yandex Object Storage defaults on an operator workstation with a trusted yc profile."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _read_bucket(bucket: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
        raise ValueError("Invalid bucket name")
    yc = shutil.which("yc")
    if not yc or not Path(yc).is_absolute():
        raise ValueError("yc is not available")
    # Keep application credentials out of the CLI environment. The active local
    # profile must have read access and belong to the operator doing the audit.
    result = subprocess.run(  # noqa: S603 - fixed read-only command, no shell
        [
            yc,
            "storage",
            "bucket",
            "get",
            bucket,
            "--full",
            "--format",
            "json",
            "--no-cli-auto-prompt",
        ],
        env={k: os.environ[k] for k in ("HOME", "PATH") if k in os.environ},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=45,
        check=True,
    )
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        raise ValueError("Unexpected bucket response")
    return data


def _retention_ok(lock: object, minimum_days: int) -> bool:
    if not isinstance(lock, dict) or lock.get("status") != "OBJECT_LOCK_STATUS_ENABLED":
        return False
    rule = lock.get("default_retention")
    if not isinstance(rule, dict) or rule.get("mode") != "MODE_COMPLIANCE" or "years" in rule:
        return False
    days = rule.get("days")
    # yc encodes the protobuf integer as a decimal string.
    if isinstance(days, str) and re.fullmatch(r"[1-9][0-9]{0,8}", days):
        days = int(days)
    return type(days) is int and days >= minimum_days


def _kms_ok(encryption: object, key_id: str) -> bool:
    if not isinstance(encryption, dict):
        return False
    rules = encryption.get("rules")
    return (
        isinstance(rules, list)
        and len(rules) == 1
        and isinstance(rules[0], dict)
        and rules[0].get("sse_algorithm") == "aws:kms"
        and rules[0].get("kms_master_key_id") == key_id
    )


def inspect_yandex_bucket(
    bucket: str, *, folder_id: str, key_id: str, minimum_days: int
) -> dict[str, str]:
    """Return fixed labels. Only audit the expected bucket and folder."""
    if type(minimum_days) is not int or minimum_days < 1:
        raise ValueError("Invalid retention period")
    if not all(re.fullmatch(r"[a-z0-9]{20}", value) for value in (folder_id, key_id)):
        raise ValueError("Invalid folder or KMS key ID")
    data = _read_bucket(bucket)
    if data.get("name") != bucket or data.get("folder_id") != folder_id:
        raise ValueError("Unexpected backup target")
    flags = data.get("anonymous_access_flags")
    checks = {
        "versioning": data.get("versioning") == "VERSIONING_ENABLED",
        "retention": _retention_ok(data.get("object_lock"), minimum_days),
        "encryption": _kms_ok(data.get("encryption"), key_id),
        "anonymous_access_disabled": isinstance(flags, dict)
        and all(flags.get(flag) is False for flag in ("read", "list", "config_read")),
    }
    return {name: "ok" if passed else "failed" for name, passed in checks.items()}
