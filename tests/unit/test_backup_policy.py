import io
from unittest.mock import Mock

import boto3
import pytest
from botocore.stub import Stubber
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.crm.services.backup_policy import inspect_bucket
from apps.crm.services.backup_remote import S3BackupTarget


def lock(**period):
    return {
        "ObjectLockConfiguration": {
            "ObjectLockEnabled": "Enabled",
            "Rule": {"DefaultRetention": {"Mode": "COMPLIANCE", **period}},
        }
    }


def encryption(algorithm="AES256"):
    return {
        "ServerSideEncryptionConfiguration": {
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": algorithm}}]
        }
    }


@pytest.fixture
def client(settings, monkeypatch):
    settings.BACKUP_TARGET_URI = "s3://private-bucket/private-prefix"
    settings.S3_ENDPOINT = "https://example.invalid"
    settings.S3_ACCESS_KEY = "example-access"
    settings.S3_SECRET_KEY = "example-secret"
    api = Mock(
        spec=["get_bucket_versioning", "get_object_lock_configuration", "get_bucket_encryption"]
    )
    api.get_bucket_versioning.return_value = {"Status": "Enabled"}
    api.get_object_lock_configuration.return_value = lock(Days=30)
    api.get_bucket_encryption.return_value = encryption()
    monkeypatch.setattr(S3BackupTarget, "_get_client", lambda self: api)
    return api


def test_only_three_read_only_calls(settings, monkeypatch):
    settings.BACKUP_TARGET_URI = "s3://private-bucket/private-prefix"
    settings.S3_ENDPOINT = "https://example.invalid"
    settings.S3_ACCESS_KEY = "example-access"
    settings.S3_SECRET_KEY = "example-secret"
    api = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        endpoint_url="https://example.invalid",
    )
    monkeypatch.setattr(S3BackupTarget, "_get_client", lambda self: api)
    expected = {"Bucket": "private-bucket"}
    output = io.StringIO()
    with Stubber(api) as stub:
        stub.add_response("get_bucket_versioning", {"Status": "Enabled"}, expected)
        stub.add_response("get_object_lock_configuration", lock(Days=30), expected)
        stub.add_response("get_bucket_encryption", encryption(), expected)
        call_command("backup_policy_check", stdout=output)
        stub.assert_no_pending_responses()
    assert output.getvalue().splitlines() == [
        "minimum_days=30",
        "versioning=ok",
        "retention=ok",
        "encryption=ok",
    ]


@pytest.mark.parametrize(
    ("method", "value", "label"),
    [
        ("get_bucket_versioning", {"Status": "Suspended"}, "versioning"),
        ("get_bucket_versioning", None, "versioning"),
        ("get_object_lock_configuration", {}, "retention"),
        ("get_object_lock_configuration", lock(Days=29), "retention"),
        ("get_object_lock_configuration", lock(Days=30, Years=1), "retention"),
        ("get_object_lock_configuration", lock(Years=True), "retention"),
        ("get_object_lock_configuration", lock(Days="30"), "retention"),
        ("get_object_lock_configuration", lock(Days=30, Mode="unknown"), "retention"),
        ("get_bucket_encryption", {}, "encryption"),
        ("get_bucket_encryption", encryption("unknown"), "encryption"),
    ],
)
def test_missing_or_invalid_protection_fails(client, method, value, label):
    getattr(client, method).return_value = value
    output = io.StringIO()
    with pytest.raises(CommandError):
        call_command("backup_policy_check", stdout=output)
    assert f"{label}=failed" in output.getvalue()


def test_permission_failure_does_not_leak_or_skip_other_checks(client):
    client.get_object_lock_configuration.side_effect = RuntimeError(
        "https://private-bucket/private-prefix?signature=example-secret"
    )
    output = io.StringIO()
    with pytest.raises(CommandError) as exc:
        call_command("backup_policy_check", stdout=output)
    assert "retention=unverified" in output.getvalue()
    assert "encryption=ok" in output.getvalue()
    assert "private" not in output.getvalue() + str(exc.value)
    assert "example-secret" not in output.getvalue() + str(exc.value)


def test_years_and_overridden_threshold(client):
    client.get_object_lock_configuration.return_value = lock(Years=1, Mode="GOVERNANCE")
    client.get_bucket_encryption.return_value = encryption("aws:kms")
    assert set(inspect_bucket(client, "bucket", 365).values()) == {"ok"}
    with pytest.raises(CommandError):
        call_command("backup_policy_check", "--minimum-days", "366")


@pytest.mark.parametrize("key", ["S3_ACCESS_KEY", "S3_SECRET_KEY", "BACKUP_TARGET_URI"])
def test_no_implicit_credentials_or_unconfigured_target(client, settings, key):
    setattr(settings, key, "")
    with pytest.raises(CommandError):
        call_command("backup_policy_check")
    assert not client.mock_calls


def test_invalid_threshold_does_not_contact_storage(client):
    with pytest.raises(CommandError):
        call_command("backup_policy_check", "--minimum-days", "0")
    assert not client.mock_calls


@pytest.mark.parametrize("endpoint", ["", "http://example.invalid", "https://", "https://["])
def test_explicit_https_endpoint_required(client, settings, endpoint):
    settings.S3_ENDPOINT = endpoint
    with pytest.raises(CommandError):
        call_command("backup_policy_check")
    assert not client.mock_calls
