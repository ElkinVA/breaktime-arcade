import io
import json
import subprocess
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.crm.services import backup_yandex
from apps.crm.services.backup_remote import S3BackupTarget

FOLDER = "f" * 20
KEY = "k" * 20


@pytest.fixture
def audit(settings, monkeypatch):
    settings.BACKUP_TARGET_URI = "s3://operator-bucket/snapshots"
    settings.S3_ENDPOINT = "https://storage.yandexcloud.net"
    settings.S3_REGION = "ru-central1"
    settings.S3_ACCESS_KEY = settings.S3_SECRET_KEY = ""
    monkeypatch.setenv("BACKUP_YC_FOLDER_ID", FOLDER)
    monkeypatch.setenv("BACKUP_YC_KMS_KEY_ID", KEY)
    monkeypatch.setenv("S3_SECRET_KEY", "do-not-inherit")
    bucket = {
        "name": "operator-bucket",
        "folder_id": FOLDER,
        "versioning": "VERSIONING_ENABLED",
        "object_lock": {
            "status": "OBJECT_LOCK_STATUS_ENABLED",
            "default_retention": {"days": "30", "mode": "MODE_COMPLIANCE"},
        },
        "encryption": {"rules": [{"sse_algorithm": "aws:kms", "kms_master_key_id": KEY}]},
        "anonymous_access_flags": {"read": False, "list": False, "config_read": False},
    }

    def run(*args, **kwargs):
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(bucket).encode())

    cli = Mock(side_effect=run)
    monkeypatch.setattr(backup_yandex.shutil, "which", lambda name: "/opt/tools/" + name)
    monkeypatch.setattr(backup_yandex.subprocess, "run", cli)
    monkeypatch.setattr(S3BackupTarget, "_get_client", lambda self: pytest.fail("unexpected S3"))
    return bucket, cli


def check(*args):
    out = io.StringIO()
    call_command("backup_policy_check", "--yandex-cloud", *args, stdout=out)
    return out.getvalue().splitlines()


def test_operator_profile_uses_one_read_only_request(audit):
    _, cli = audit
    assert check() == [
        "source=yandex-cloud",
        "minimum_days=30",
        "versioning=ok",
        "retention=ok",
        "encryption=ok",
        "anonymous_access_disabled=ok",
    ]
    cli.assert_called_once()
    assert cli.call_args.args[0] == [
        "/opt/tools/yc",
        "storage",
        "bucket",
        "get",
        "operator-bucket",
        "--full",
        "--format",
        "json",
        "--no-cli-auto-prompt",
    ]
    opts = cli.call_args.kwargs
    assert opts["env"].keys() <= {"HOME", "PATH"}
    assert opts["timeout"] > 0 and opts["check"]
    assert opts["stderr"] == opts["stdin"] == subprocess.DEVNULL
    assert not opts.get("shell")


@pytest.mark.parametrize(
    ("field", "value", "label"),
    [
        ("versioning", "VERSIONING_SUSPENDED", "versioning"),
        ("object_lock", None, "retention"),
        ("object_lock.status", "OBJECT_LOCK_STATUS_DISABLED", "retention"),
        ("object_lock.default_retention", {}, "retention"),
        ("object_lock.default_retention.mode", "MODE_GOVERNANCE", "retention"),
        ("object_lock.default_retention.days", "29", "retention"),
        ("object_lock.default_retention.days", True, "retention"),
        ("object_lock.default_retention.days", "30.0", "retention"),
        ("object_lock.default_retention.years", 1, "retention"),
        ("encryption", None, "encryption"),
        ("encryption.rules", [], "encryption"),
        ("encryption.rules", [{}, {}], "encryption"),
        (
            "encryption.rules",
            [{"sse_algorithm": "aws:kms", "kms_master_key_id": "other"}],
            "encryption",
        ),
        ("encryption.rules", [{"sse_algorithm": "AES256", "kms_master_key_id": KEY}], "encryption"),
        ("anonymous_access_flags", {}, "anonymous_access_disabled"),
        ("anonymous_access_flags.read", True, "anonymous_access_disabled"),
        ("anonymous_access_flags.config_read", True, "anonymous_access_disabled"),
        ("anonymous_access_flags.list", 0, "anonymous_access_disabled"),
    ],
)
def test_failed_checks_are_named(audit, field, value, label):
    item, _ = audit
    *parents, attr = field.split(".")
    for parent in parents:
        item = item[parent]
    item[attr] = value
    output = io.StringIO()
    with pytest.raises(CommandError):
        call_command("backup_policy_check", "--yandex-cloud", stdout=output)
    assert f"{label}=failed" in output.getvalue().splitlines()


def test_stricter_period(audit):
    with pytest.raises(CommandError):
        check("--minimum-days", "31")


@pytest.mark.parametrize("attr", ["name", "folder_id"])
def test_reject_other_target(audit, attr):
    bucket, _ = audit
    bucket[attr] = "other"
    with pytest.raises(CommandError):
        check()


@pytest.mark.parametrize("var", ["BACKUP_YC_FOLDER_ID", "BACKUP_YC_KMS_KEY_ID"])
def test_expected_ids_required_before_cli(audit, monkeypatch, var):
    _, cli = audit
    for bad in ("", " " * 20, "bad"):
        monkeypatch.setenv(var, bad)
        with pytest.raises(CommandError):
            check()
    cli.assert_not_called()


@pytest.mark.parametrize(
    ("attr", "bad"),
    [
        ("S3_ENDPOINT", "https://storage.yandexcloud.net.example.org"),
        ("S3_REGION", "different"),
        ("BACKUP_TARGET_URI", ""),
        ("BACKUP_TARGET_URI", "s3://--help"),
        ("BACKUP_TARGET_URI", "s3://name@operator-bucket/path"),
    ],
)
def test_wrong_settings_do_not_reach_cli(audit, settings, attr, bad):
    _, cli = audit
    setattr(settings, attr, bad)
    with pytest.raises(CommandError):
        check()
    cli.assert_not_called()


@pytest.mark.parametrize(
    "outcome",
    [
        subprocess.TimeoutExpired("sensitive", 45),
        subprocess.CalledProcessError(1, ["sensitive"]),
        subprocess.CompletedProcess([], 0, stdout=b"[]"),
        subprocess.CompletedProcess([], 0, stdout=b"sensitive invalid json"),
    ],
)
def test_no_error_details_or_fallback(audit, outcome, capsys):
    _, cli = audit
    cli.side_effect = [outcome]
    with pytest.raises(CommandError) as error:
        call_command("backup_policy_check", "--yandex-cloud")
    captured = capsys.readouterr()
    assert captured.out == "source=yandex-cloud\n"
    for private in ("sensitive", "operator-bucket", FOLDER, KEY):
        assert private not in captured.err + str(error.value)
    cli.assert_called_once()


def test_default_does_not_invoke_cli(audit):
    _, cli = audit
    with pytest.raises(CommandError, match="S3_ACCESS_KEY"):
        call_command("backup_policy_check")
    cli.assert_not_called()
