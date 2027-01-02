"""Synthetic storage failures. Never open a real bucket or use a project evidence path."""

import errno
import io
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.core.config import get_settings
from app.core.exceptions import StorageUnavailableError
from app.services import attendance_evidence_service as evidence
from app.services.storage_profile_service import StorageTarget

KEY = "synthetic/proof.jpg"
PHOTO = b"synthetic evidence"


def submit(target):
    return evidence.put_storage_bytes(
        target, storage_key=KEY, data=PHOTO, content_type="image/jpeg"
    )


@pytest.mark.parametrize("phase", ["flush", "replace"])
def test_local_full_disk_keeps_old_proof_and_permits_retry(monkeypatch, tmp_path, phase):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "attendance_evidence_local_dir", str(tmp_path))
    target = StorageTarget(backend="local")
    previous = tmp_path / KEY
    previous.parent.mkdir()
    previous.write_bytes(b"confirmed")

    def full(*_args):
        raise OSError(errno.ENOSPC, "synthetic-private-path")

    with monkeypatch.context() as fault:
        if phase == "flush":
            fault.setattr(os, "fsync", full)
        else:
            fault.setattr(Path, "replace", full)
        with pytest.raises(StorageUnavailableError) as raised:
            submit(target)
        assert raised.value.status_code == 503
        assert "synthetic-private-path" not in raised.value.detail
    assert previous.read_bytes() == b"confirmed"
    assert list(previous.parent.iterdir()) == [previous]
    assert submit(target) == "local"
    assert previous.read_bytes() == PHOTO


@pytest.mark.parametrize("phase", ["connect", "write", "read", "short", "extra", "timeout"])
def test_storage_recovery_after_network_or_integrity_failure(monkeypatch, phase):
    monkeypatch.setattr(get_settings(), "receipt_standby", "fixture")
    target = StorageTarget(backend="s3", bucket="fixture")
    store = Mock()
    factory = Mock(return_value=store)
    monkeypatch.setattr(evidence, "build_s3_client", factory)
    fault = TimeoutError("synthetic-private-endpoint")
    body = io.BytesIO({"short": PHOTO[:-1], "extra": PHOTO + b"X"}.get(phase, PHOTO))
    store.get_object.return_value = {"Body": body}
    if phase == "connect":
        factory.side_effect = fault
    elif phase == "write":
        store.put_object.side_effect = fault
    elif phase == "read":
        store.get_object.side_effect = fault
    elif phase == "timeout":
        body.read = Mock(side_effect=fault)

    with pytest.raises(StorageUnavailableError) as raised:
        submit(target)
    assert raised.value.status_code == 503
    assert "synthetic-private-endpoint" not in raised.value.detail
    if phase in {"short", "extra", "timeout"}:
        assert body.closed

    factory.side_effect = store.put_object.side_effect = store.get_object.side_effect = None
    restored = io.BytesIO(PHOTO)
    store.get_object.return_value = {"Body": restored}
    assert submit(target) == "s3"
    assert restored.closed
    store.create_bucket.assert_not_called()
    assert all(
        c.kwargs["Key"] == KEY and c.kwargs["Body"] == PHOTO
        for c in store.put_object.call_args_list
    )


@pytest.mark.parametrize("status", [403, 404])
def test_provision_only_missing_dev_bucket(monkeypatch, status):
    from botocore.exceptions import ClientError

    target = StorageTarget(backend="s3", bucket="fixture")
    store = Mock()
    store.head_bucket.side_effect = ClientError(
        {"ResponseMetadata": {"HTTPStatusCode": status}}, "HeadBucket"
    )
    monkeypatch.setattr(evidence, "build_s3_client", lambda _: store)
    # Write-only users can have PUT permission without bucket listing access.
    assert submit(target) == "s3"
    if status == 404:
        store.create_bucket.assert_called_once_with(Bucket=target.bucket)
    else:
        store.create_bucket.assert_not_called()
    store.put_object.assert_called_once()


def test_staging_never_creates_bucket(monkeypatch):
    monkeypatch.setattr(get_settings(), "app_env", "staging")
    target = StorageTarget(backend="s3", bucket="fixture")
    store = Mock()
    monkeypatch.setattr(evidence, "build_s3_client", lambda _: store)
    store.put_object.side_effect = ConnectionError("offline")
    with pytest.raises(StorageUnavailableError):
        submit(target)
    store.head_bucket.assert_not_called()
    store.create_bucket.assert_not_called()
