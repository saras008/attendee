import asyncio
from datetime import date
from uuid import uuid4

import pytest
from types import SimpleNamespace
from app.core.exceptions import StorageUnavailableError
from datetime import datetime, timezone

from app.core.exceptions import ValidationError
from app.services.storage_profile_service import StorageTarget
from app.services.sync_media_service import verify_direct_upload
from app.jobs.prune_orphan_direct_uploads import prune_orphan_direct_uploads
from app.attendance.services.attendance_engine import _gates
from app.attendance.contracts import PolicySnapshot
from app.attendance.schemas import EvidenceBase, BiometricEvidence


@pytest.fixture(autouse=True)
def _stub_database_lock_for_storage_unit_tests(monkeypatch):
    async def lock(_db, _key):
        return None

    monkeypatch.setattr("app.services.sync_media_service.lock_media_key", lock)


@pytest.mark.parametrize("versioned", [False, True])
def test_direct_upload_commit_only_requires_head_metadata(monkeypatch, versioned):
    organization_id = uuid4()
    event_id = uuid4()
    profile_id = uuid4()
    object_key = (
        f"v2/patrol/{organization_id}/2026/12/12/{event_id}.jpg" if versioned
        else f"tenants/{organization_id}/patrol/2026/12/11/{event_id}.jpg"
    )

    class Client:
        def head_object(self, **kwargs):
            assert kwargs["Key"] == object_key
            return {"ContentLength": 42, "ContentType": "image/jpeg"}

        def get_object(self, **kwargs):
            raise AssertionError("metadata commit must not download the object")

    async def target(_db, requested_profile_id):
        assert requested_profile_id == profile_id
        return StorageTarget(
            backend="s3",
            profile_id=profile_id,
            bucket="bucket",
        )

    monkeypatch.setattr(
        "app.services.sync_media_service.get_target_for_profile_id", target
    )
    monkeypatch.setattr(
        "app.services.sync_media_service.build_s3_client", lambda _target: Client()
    )

    result = asyncio.run(
        verify_direct_upload(
            object(),
            organization_id=organization_id,
            category="patrol",
            event_uuid=event_id,
            captured_date=date(2026, 12, 11),
            operational_date=date(2026, 12, 12),
            object_key=object_key,
            storage_profile_id=profile_id,
            byte_size=42,
        )
    )
    assert result["storage_key"] == object_key


def test_direct_upload_commit_rejects_wrong_content_type(monkeypatch):
    organization_id = uuid4()
    event_id = uuid4()
    profile_id = uuid4()
    object_key = (
        f"tenants/{organization_id}/patrol/2026/12/11/{event_id}.jpg"
    )

    class Client:
        def head_object(self, **kwargs):
            return {"ContentLength": 42, "ContentType": "text/plain"}

    async def target(_db, _profile_id):
        return StorageTarget(
            backend="s3",
            profile_id=profile_id,
            bucket="bucket",
        )

    monkeypatch.setattr(
        "app.services.sync_media_service.get_target_for_profile_id", target
    )
    monkeypatch.setattr(
        "app.services.sync_media_service.build_s3_client", lambda _target: Client()
    )

    with pytest.raises(ValidationError, match="content type"):
        asyncio.run(
            verify_direct_upload(
                object(),
                organization_id=organization_id,
                category="patrol",
                event_uuid=event_id,
                captured_date=date(2026, 12, 11),
                object_key=object_key,
                storage_profile_id=profile_id,
                byte_size=42,
            )
        )


def test_direct_upload_storage_auth_failure_is_retryable(monkeypatch):
    organization_id = uuid4()
    event_id = uuid4()
    profile_id = uuid4()
    object_key = (
        f"tenants/{organization_id}/patrol/2026/12/11/{event_id}.jpg"
    )

    class ClientError(Exception):
        response = {
            "ResponseMetadata": {"HTTPStatusCode": 403},
            "Error": {"Code": "AccessDenied"},
        }

    class Client:
        def head_object(self, **kwargs):
            raise ClientError()

    async def target(_db, _profile_id):
        return StorageTarget(backend="s3", profile_id=profile_id, bucket="bucket")

    monkeypatch.setattr(
        "app.services.sync_media_service.get_target_for_profile_id", target
    )
    monkeypatch.setattr(
        "app.services.sync_media_service.build_s3_client", lambda _target: Client()
    )

    with pytest.raises(StorageUnavailableError):
        asyncio.run(
            verify_direct_upload(
                object(),
                organization_id=organization_id,
                category="patrol",
                event_uuid=event_id,
                captured_date=date(2026, 12, 11),
                object_key=object_key,
                storage_profile_id=profile_id,
                byte_size=42,
            )
        )


def test_orphan_cleanup_keeps_referenced_objects_and_supports_dry_run(
    monkeypatch,
):
    profile_id = uuid4()
    profile = SimpleNamespace(id=profile_id, bucket="bucket")
    tenant = uuid4()
    artifact = SimpleNamespace(
        storage_profile_id=None,
        storage_key=f"v2/attendance/{tenant}/2026/12/11/{uuid4()}.jpg",
    )
    v2_orphan = f"v2/patrol/{tenant}/2026/12/11/{uuid4()}.jpg"
    referenced = SimpleNamespace(
        photo_storage_profile_id=profile_id,
        photo_storage_key="tenants/org/patrol/old.jpg",
    )
    activity = SimpleNamespace(
        payload={
            "photo": {
                "storage_profile_id": str(profile_id),
                "storage_key": "tenants/org/issue/kept.jpg",
            }
        }
    )

    class Result:
        def __init__(self, values):
            self.values = values

        def all(self):
            return self.values

    class DB:
        def __init__(self):
            self.results = iter(([artifact], [referenced], [activity], [profile]))

        async def scalars(self, _statement):
            return Result(next(self.results))

    class Client:
        deleted = []

        def list_objects_v2(self, **kwargs):
            from datetime import datetime, timezone

            old = datetime(2020, 1, 1, tzinfo=timezone.utc)
            if kwargs["Prefix"] == "v2/":
                return {"Contents": [
                    {"Key": artifact.storage_key, "LastModified": old},
                    {"Key": v2_orphan, "LastModified": old},
                    {"Key": "v2/unrelated.txt", "LastModified": old},
                ], "IsTruncated": False}
            return {
                "Contents": [
                    {"Key": referenced.photo_storage_key, "LastModified": old},
                    {"Key": "tenants/org/issue/kept.jpg", "LastModified": old},
                    {"Key": "tenants/org/attendance/orphan.jpg", "LastModified": old},
                ],
                "IsTruncated": False,
            }

        def delete_object(self, **kwargs):
            self.deleted.append(kwargs["Key"])

    client = Client()
    monkeypatch.setattr(
        "app.jobs.prune_orphan_direct_uploads._target_from_profile",
        lambda _profile: StorageTarget(backend="s3", bucket="bucket"),
    )
    monkeypatch.setattr(
        "app.jobs.prune_orphan_direct_uploads.build_s3_client",
        lambda _target: client,
    )

    result = asyncio.run(prune_orphan_direct_uploads(DB(), dry_run=True))
    assert result == {"scanned": 5, "deleted": 2, "dry_run": True}
    assert client.deleted == []


def test_orphan_cleanup_rechecks_late_references_and_recent_reuploads(monkeypatch):
    from app.jobs import prune_orphan_direct_uploads as job

    org_id = uuid4()
    profile = SimpleNamespace(id=uuid4(), bucket="test")
    keys = [f"v2/cleaning/{org_id}/2026/12/10/{uuid4()}.jpg" for _ in range(3)]
    now = datetime(2026, 12, 14, tzinfo=timezone.utc)
    old = datetime(2020, 1, 1, tzinfo=timezone.utc)
    held = []
    deleted = []

    class DB:
        async def scalars(self, _statement):
            return SimpleNamespace(all=lambda: [profile])

    class Client:
        def list_objects_v2(self, *, Bucket, Prefix):
            return {"Contents": [{"Key": key, "LastModified": old} for key in keys] if Prefix == "v2/" else []}

        def head_object(self, *, Bucket, Key):
            return {"LastModified": now if Key == keys[1] else old}

        def delete_object(self, *, Bucket, Key):
            deleted.append(Key)

    async def initial_references(_db):
        return set()

    async def lock(_db, key):
        held.append(key)

    async def referenced(_db, key):
        assert key in held
        return key == keys[0]

    monkeypatch.setattr(job, "_referenced_keys", initial_references)
    monkeypatch.setattr(job, "lock_media_key", lock)
    monkeypatch.setattr(job, "media_key_is_referenced", referenced)
    monkeypatch.setattr(job, "_target_from_profile", lambda _: StorageTarget(backend="s3", bucket="test"))
    monkeypatch.setattr(job, "build_s3_client", lambda _: Client())

    result = asyncio.run(job.prune_orphan_direct_uploads(DB(), now=now))
    assert result == {"scanned": 3, "deleted": 1, "dry_run": False}
    assert deleted == [keys[2]]


def test_evidence_only_attendance_hydrates_direct_upload(monkeypatch):
    organization_id = uuid4()
    upload_id = uuid4()
    evidence = BiometricEvidence(
        session_token="s" * 16,
        nonce="n" * 16,
        challenge_response="none",
        direct_uploads=[
            {
                "event_uuid": upload_id,
                "object_key": "tenants/org/attendance/2026/12/11/event.jpg",
                "storage_profile_id": uuid4(),
                "byte_size": 5,
                "sha256": "a" * 64,
            }
        ],
    )
    payload = EvidenceBase(
        session_id=uuid4(),
        session_token="a" * 16,
        latitude=-6.2,
        longitude=106.8,
        gps_accuracy_meters=5,
        device_timestamp=datetime(2026, 12, 11, tzinfo=timezone.utc),
        idempotency_key="evidence-only-1",
        biometric_evidence=evidence,
    )
    policy = PolicySnapshot(
        policy_id=uuid4(),
        organization_id=organization_id,
        office_id=uuid4(),
        values={
            "geofence_required": False,
            "biometric_required": False,
            "geofence_radius_meters": 100,
        },
    )

    async def load(_db, **_kwargs):
        return b"image"

    monkeypatch.setattr(
        "app.attendance.services.attendance_engine.load_direct_upload", load
    )
    async def get_office(*_args):
        return SimpleNamespace(timezone="Asia/Jakarta")

    result = asyncio.run(
        _gates(
            SimpleNamespace(get=get_office),
            SimpleNamespace(organization_id=organization_id),
            SimpleNamespace(office_id=policy.office_id),
            payload,
            policy,
            None,
            datetime(2026, 12, 11, tzinfo=timezone.utc),
        )
    )
    assert result[1].status == "not_required"
    assert evidence.frames == ["aW1hZ2U="]
