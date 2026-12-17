"""Remote conditional writes, pinned downloads and safe operator output."""

import base64
import hashlib
import io
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.crm.services.backup_remote import BackupRemoteError, S3BackupTarget


def error(code):
    return ClientError({"Error": {"Code": code}}, "PutObject")


@pytest.fixture
def store(settings, monkeypatch):
    settings.S3_ENDPOINT = "https://example.invalid"
    settings.S3_ACCESS_KEY = "probe-access"
    settings.S3_SECRET_KEY = "probe-secret"
    settings.BACKUP_TARGET_URI = "s3://synthetic/prefix"
    client = Mock(spec=["head_object", "put_object", "get_object"])
    monkeypatch.setattr(S3BackupTarget, "_get_client", lambda self: client)
    return client


def test_conditional_put_retries_without_optional_checksum(store, tmp_path):
    payload = b"ciphertext"
    marker = tmp_path / "test"
    marker.write_bytes(payload)
    store.head_object.side_effect = [error("404"), {"ContentLength": len(payload)}]
    store.put_object.side_effect = [error("InvalidRequest"), {}]
    store.get_object.return_value = {"Body": io.BytesIO(payload)}
    obj = S3BackupTarget.from_settings().upload(marker, "copy.bin")
    first, retry = store.put_object.call_args_list
    for attempt in (first, retry):
        assert attempt.kwargs["IfNoneMatch"] == "*"
        assert attempt.kwargs["ContentMD5"] == "y1RhZ0j93C+2B7nrQxLuPQ=="
    assert first.kwargs["ChecksumAlgorithm"] == "SHA256"
    assert "ChecksumSHA256" not in retry.kwargs and "ChecksumAlgorithm" not in retry.kwargs
    assert obj.readback_verified and obj.sha256 == hashlib.sha256(payload).hexdigest()


@pytest.mark.parametrize(
    ("case", "succeeds"),
    [
        ("ok", True),
        ("ignored", False),
        ("denied", False),
        ("unversioned", False),
        ("changed", False),
        ("wrong_version", False),
        ("corrupt", False),
    ],
)
def test_probe_attempts_second_put_and_checks_version(store, case, succeeds):
    sent = []

    def put_object(**kwargs):
        data = kwargs["Body"].read()
        sent.append(data)
        assert kwargs["Bucket"] == "synthetic"
        assert kwargs["Key"].startswith("prefix/probes/")
        assert kwargs["IfNoneMatch"] == "*"
        assert base64.b64decode(kwargs["ChecksumSHA256"]) == hashlib.sha256(data).digest()
        if case == "unversioned":
            return {}
        if len(sent) == 1:
            return {"VersionId": "v1"}
        if case == "ignored":
            return {"VersionId": "v2"}
        raise error("AccessDenied" if case == "denied" else "PreconditionFailed")

    def head_object(**kwargs):
        if not sent:
            raise error("404")
        version = "v2" if case == "changed" and len(sent) > 1 else "v1"
        return {
            "ContentLength": 64,
            "ChecksumSHA256": base64.b64encode(hashlib.sha256(sent[0]).digest()).decode(),
            "VersionId": version if case != "unversioned" else "null",
        }

    def get_object(**kwargs):
        assert kwargs["VersionId"] == "v1"
        return {
            "Body": io.BytesIO(sent[1] if case == "corrupt" else sent[0]),
            "VersionId": "v0" if case == "wrong_version" else "v1",
        }

    store.head_object.side_effect = head_object
    store.put_object.side_effect = put_object
    store.get_object.side_effect = get_object
    target = S3BackupTarget.from_settings()
    if succeeds:
        out = io.StringIO()
        call_command("backup_storage_probe", "--confirm-bucket", "synthetic", stdout=out)
        assert out.getvalue().strip() == "conditional_put=ok version_download=ok sha256=ok"
        store.get_object.assert_called_once()
    else:
        with pytest.raises(BackupRemoteError):
            target.probe_storage()
    assert len(sent) == (1 if case == "unversioned" else 2)
    if len(sent) == 2:
        assert sent[0] != sent[1]
        first, second = store.put_object.call_args_list
        assert first.kwargs["Key"] == second.kwargs["Key"]


@pytest.mark.parametrize("reason", ["wrong_bucket", "http", "absent_key"])
def test_probe_refuses_unconfirmed_target(store, settings, reason):
    if reason == "http":
        settings.S3_ENDPOINT = "http://example.invalid"
    if reason == "absent_key":
        settings.S3_SECRET_KEY = ""
    with pytest.raises(CommandError):
        bucket = "other" if reason == "wrong_bucket" else "synthetic"
        call_command("backup_storage_probe", "--confirm-bucket", bucket)
    assert not store.mock_calls


def test_probe_outputs_no_secrets(store):
    store.head_object.side_effect = ValueError("probe-secret")
    with pytest.raises(CommandError) as exc:
        call_command("backup_storage_probe", "--confirm-bucket", "synthetic")
    assert "probe-secret" not in str(exc.value)
    assert exc.value.__suppress_context__


def test_https_request_carries_both_digests_without_streaming_trailers(settings, tmp_path):
    """Inspect botocore's final request without allowing network I/O."""
    settings.S3_ENDPOINT = "https://example.invalid"
    settings.S3_ACCESS_KEY = "probe-access"
    settings.S3_SECRET_KEY = "probe-secret"
    settings.S3_REGION = "us-east-1"
    target = S3BackupTarget("s3://synthetic/prefix")
    client = target._get_client()
    sent = []

    def intercept(request, **kwargs):
        sent.append(request.headers)
        raise error("InvalidRequest" if len(sent) == 1 else "PreconditionFailed")

    client.meta.events.register("before-send.s3.PutObject", intercept)
    marker = tmp_path / "test.bin"
    marker.write_bytes(b"ciphertext")
    with pytest.raises(BackupRemoteError, match="уже существует"):
        target._put_if_absent(marker, "copy.bin")
    first, retry = sent
    for headers in sent:
        assert headers["Content-MD5"] == b"y1RhZ0j93C+2B7nrQxLuPQ=="
        assert headers["If-None-Match"] == b"*"
        assert headers.get("x-amz-trailer") is None
        assert headers.get("Transfer-Encoding") is None
    expected = hashlib.sha256(marker.read_bytes()).digest()
    assert first["x-amz-checksum-sha256"] == base64.b64encode(expected)
    assert not any(key.lower().startswith("x-amz-checksum-") for key in retry)
