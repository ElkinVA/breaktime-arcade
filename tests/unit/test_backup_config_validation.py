"""Production backup configuration contract and startup validation."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from config.settings.backup_validation import MAX_SINGLE_PUT_BYTES, validate_backup_configuration

ROOT = Path(__file__).resolve().parents[2]
PASSPHRASE = "production-backup-passphrase-001"
EXPECTED_SINGLE_PUT = "5000000000"


def _template_value(name: str, key: str) -> str:
    values = [
        line.split("=", 1)[1].strip()
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines()
        if line.startswith(f"{key}=")
    ]
    assert len(values) == 1, f"{key} must appear exactly once in {name}: {values}"
    return values[0]


def _valid_env() -> dict[str, str]:
    return {
        "BACKUP_ENCRYPTION_REQUIRED": "True",
        "BACKUP_UPLOAD_REQUIRED": "True",
        "BACKUP_TARGET_URI": "s3://owner-bucket/backups",
        "BACKUP_PASSPHRASE": PASSPHRASE,
        "BACKUP_PASSPHRASE_FILE": "",
        "BACKUP_KEY_ID": "prod-2026-11",
        "S3_ENDPOINT": "https://s3.owner.example",
        "S3_ACCESS_KEY": "test-access-key",
        "S3_SECRET_KEY": "test-secret-key",
        "DEBUG": "False",
    }


def test_valid_backup_contract_passes() -> None:
    assert validate_backup_configuration(_valid_env()) == []


@pytest.mark.parametrize("name", (".env.example", ".env.production.example"))
def test_environment_templates_use_decimal_5gb_single_put_limit(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    value = _template_value(name, "S3_MAX_SINGLE_PUT_BYTES")

    assert value == EXPECTED_SINGLE_PUT
    assert int(value) == MAX_SINGLE_PUT_BYTES
    assert "S3_MAX_SINGLE_PUT_BYTES=5368709120" not in text


def test_default_single_put_limit_without_environment_override() -> None:
    process_env = os.environ.copy()
    process_env.pop("S3_MAX_SINGLE_PUT_BYTES", None)
    process_env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(  # noqa: S603 - fixed interpreter and local module
        [
            sys.executable,
            "-c",
            "from config.settings.base import S3_MAX_SINGLE_PUT_BYTES; "
            "print(S3_MAX_SINGLE_PUT_BYTES)",
        ],
        cwd=ROOT,
        env=process_env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == EXPECTED_SINGLE_PUT


def test_template_fix_does_not_weaken_production_validation() -> None:
    valid = _run_import(
        "config.settings.prod",
        {
            **_valid_env(),
            "S3_MAX_SINGLE_PUT_BYTES": EXPECTED_SINGLE_PUT,
            "BA_RUNTIME_ROLE": "web",
        },
    )
    assert valid.returncode == 0, valid.stderr

    invalid = _run_import(
        "config.settings.prod",
        {
            **_valid_env(),
            "S3_MAX_SINGLE_PUT_BYTES": "5000000001",
            "BA_RUNTIME_ROLE": "web",
        },
    )
    assert invalid.returncode != 0
    assert "S3_MAX_SINGLE_PUT_BYTES" in invalid.stderr


@pytest.mark.parametrize("value", ["5000000000", "1000000"])
def test_single_put_limit_accepts_owner_value_at_or_below_aws_limit(value: str) -> None:
    env = _valid_env()
    env["S3_MAX_SINGLE_PUT_BYTES"] = value

    assert validate_backup_configuration(env) == []


@pytest.mark.parametrize("value", ["0", "-1", "5000000001", "not-a-number", "+500", "5_0"])
def test_single_put_limit_rejects_invalid_or_above_aws_limit(value: str) -> None:
    env = _valid_env()
    env["S3_MAX_SINGLE_PUT_BYTES"] = value

    assert any(
        "S3_MAX_SINGLE_PUT_BYTES" in problem for problem in validate_backup_configuration(env)
    )


def test_missing_target_and_passphrase_are_reported() -> None:
    env = _valid_env()
    env["BACKUP_TARGET_URI"] = ""
    env["BACKUP_PASSPHRASE"] = ""
    problems = validate_backup_configuration(env)

    assert any("BACKUP_TARGET_URI" in problem for problem in problems)
    assert any("BACKUP_PASSPHRASE" in problem for problem in problems)


def test_missing_owner_key_endpoint_and_credentials_are_reported() -> None:
    env = _valid_env()
    for name in ("BACKUP_KEY_ID", "S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"):
        env[name] = ""
    problems = validate_backup_configuration(env)

    for name in ("BACKUP_KEY_ID", "S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"):
        assert any(name in problem for problem in problems), (name, problems)


def test_flags_alone_do_not_make_a_valid_offsite_contract() -> None:
    problems = validate_backup_configuration(
        {
            "BACKUP_ENCRYPTION_REQUIRED": "True",
            "BACKUP_UPLOAD_REQUIRED": "True",
            "BACKUP_REQUIRE_RESTORE_VERIFICATION": "True",
            "BACKUP_PASSPHRASE": PASSPHRASE,
        }
    )

    assert problems
    assert not any("BACKUP_REQUIRE_RESTORE_VERIFICATION" in problem for problem in problems)


def test_target_credentials_query_and_http_endpoint_are_rejected() -> None:
    env = _valid_env()
    env["BACKUP_TARGET_URI"] = "s3://user:pass@bucket/prefix?token=secret"
    assert any("credentials" in problem for problem in validate_backup_configuration(env))

    env = _valid_env()
    env["S3_ENDPOINT"] = "http://s3.internal"
    assert any("HTTPS" in problem for problem in validate_backup_configuration(env))


def test_placeholder_owner_values_are_rejected() -> None:
    env = _valid_env()
    env.update(
        {
            "BACKUP_TARGET_URI": "s3://<bucket>/<prefix>",
            "S3_ENDPOINT": "<https://s3-provider.example>",
            "S3_ACCESS_KEY": "<access-key>",
            "S3_SECRET_KEY": "<secret-key>",
        }
    )
    problems = validate_backup_configuration(env)

    for name in ("BACKUP_TARGET_URI", "S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"):
        assert any(name in problem and "placeholder" in problem for problem in problems), name


def test_passphrase_file_mode_is_checked(tmp_path: Path) -> None:
    secret = tmp_path / "backup.pass"
    secret.write_text(PASSPHRASE, encoding="utf-8")
    secret.chmod(0o644)
    env = _valid_env()
    env.pop("BACKUP_PASSPHRASE")
    env["BACKUP_PASSPHRASE_FILE"] = str(secret)
    assert any("0600" in problem for problem in validate_backup_configuration(env))

    secret.chmod(0o600)
    assert validate_backup_configuration(env) == []


def _run_import(settings_module: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    process_env = os.environ.copy()
    # An ambient staging/build profile must not turn a negative prod-import
    # test into a false failure (the module is explicit in this helper).
    process_env.pop("BA_SETTINGS_PROFILE", None)
    process_env.update(
        {
            "PYTHONPATH": str(ROOT),
            "DJANGO_SETTINGS_MODULE": settings_module,
            "BA_CONFIG_CHECK": "1",
        }
    )
    process_env.update(env)
    return subprocess.run(  # noqa: S603 - fixed interpreter and local module
        [sys.executable, "-c", f"import {settings_module}"],
        cwd=ROOT,
        env=process_env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_build_settings_import_without_owner_backup_contract() -> None:
    result = _run_import("config.settings.build", {})

    assert result.returncode == 0, result.stderr


def test_prod_startup_fails_without_backup_target() -> None:
    result = _run_import("config.settings.prod", {"BA_RUNTIME_ROLE": "web"})

    assert result.returncode != 0
    assert "Production backup configuration is invalid" in result.stderr
    assert "BACKUP_TARGET_URI" in result.stderr
    assert PASSPHRASE not in result.stderr


def test_prod_startup_accepts_valid_owner_contract() -> None:
    result = _run_import("config.settings.prod", {**_valid_env(), "BA_RUNTIME_ROLE": "web"})

    assert result.returncode == 0, result.stderr


def test_secretless_zip_worker_and_staging_skip_backup_secret_contract() -> None:
    worker = _run_import(
        "config.settings.prod",
        {"BA_RUNTIME_ROLE": "zip-worker", "BACKUP_ENCRYPTION_REQUIRED": "True"},
    )
    assert worker.returncode == 0, worker.stderr

    staging = _run_import("config.settings.staging", {"BACKUP_PASSPHRASE": PASSPHRASE})
    assert staging.returncode == 0, staging.stderr
