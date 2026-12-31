import asyncio
import hashlib
import io
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.backups import receipts
from app.core.config import get_settings
from app.core.exceptions import StorageUnavailableError, ValidationError
from app.services import attendance_evidence_service as evidence
from app.services import sync_media_service as media
from app.services.storage_profile_service import StorageTarget


def test_production_requires_standby_and_scopes_receipts():
    cfg = SimpleNamespace(api_v1_prefix="/api/v1", app_env="production", receipt_standby="")
    for path in (
        "guard/sos",
        "guard/scans",
        "attendance/check-in",
        "attendance/sync/batches",
        "driver/offline/id/sync",
        "cleaning/checklists",
        "photo-reviews",
    ):
        assert receipts.protected("POST", "/api/v1/" + path, cfg)
    assert receipts.protected("GET", "/api/v1/attendance/sync/batches/id", cfg)
    assert not receipts.protected("POST", "/api/v1/auth/login", cfg)
    assert not asyncio.run(receipts.confirmed(cfg))


def test_storage_error_never_confirms_receipt(monkeypatch):
    monkeypatch.setattr(get_settings(), "receipt_standby", "fixture")
    target = StorageTarget(backend="s3", profile_id=uuid4(), bucket="bucket")

    class Broken:
        def head_bucket(self, **kwargs):
            pass

        def put_object(self, **kwargs):
            pass

        def get_object(self, **kwargs):
            return {"Body": io.BytesIO(b"corrupt")}

    monkeypatch.setattr(evidence, "build_s3_client", lambda _: Broken())
    for backend in (target, StorageTarget(backend="local", profile_id=None)):
        with pytest.raises(StorageUnavailableError):
            evidence.put_storage_bytes(
                backend, storage_key="test", data=b"proof", content_type="image/jpeg"
            )


def test_finalize_direct_photo_verifies_and_separates_upload(monkeypatch):
    org, event, profile = uuid4(), uuid4(), uuid4()
    key = f"v2/patrol/{org}/2026/12/12/{event}.jpg"
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (96, 96)).save(out, format="JPEG")
    photo = out.getvalue()
    objects = {key: photo}
    monkeypatch.setattr(get_settings(), "receipt_standby", "fixture")

    class Store:
        def head_bucket(self, **kwargs):
            pass

        def head_object(self, **kwargs):
            return {"ContentType": "image/jpeg", "ContentLength": len(objects[key])}

        def get_object(self, **kwargs):
            return {"Body": io.BytesIO(objects[kwargs["Key"]])}

        def put_object(self, **kwargs):
            objects[kwargs["Key"]] = kwargs["Body"]

    async def target(*args):
        return StorageTarget(backend="s3", profile_id=profile, bucket="bucket")

    async def lock(*args):
        pass

    monkeypatch.setattr(media, "get_target_for_profile_id", target)
    monkeypatch.setattr(media, "lock_media_key", lock)
    for module in (media, evidence):
        monkeypatch.setattr(module, "build_s3_client", lambda _: Store())

    def submit(digest):
        return asyncio.run(
            media.verify_direct_upload(
                None,
                organization_id=org,
                category="patrol",
                event_uuid=event,
                captured_date=date(2026, 12, 12),
                object_key=key,
                storage_profile_id=profile,
                byte_size=len(objects[key]),
                expected_sha256=digest,
            )
        )

    with pytest.raises(ValidationError):
        submit("0" * 64)
    objects[key] = b"not a JPEG"
    with pytest.raises(ValidationError, match="Invalid JPEG"):
        submit(hashlib.sha256(objects[key]).hexdigest())
    objects[key] = photo
    final = submit(hashlib.sha256(photo).hexdigest())["storage_key"]
    objects[key] = b"other"
    assert objects[final] == photo


@pytest.mark.parametrize("invalid", ["other_tenant", "oversize", "empty"])
def test_invalid_direct_declaration_rejected_before_storage(invalid):
    org, event = uuid4(), uuid4()
    prefix = uuid4() if invalid == "other_tenant" else org
    size = {"oversize": get_settings().max_upload_bytes + 1, "empty": 0}.get(invalid, 128)
    with pytest.raises(ValidationError, match="size|tenant"):
        asyncio.run(media.verify_direct_upload(
            None, organization_id=org, category="patrol", event_uuid=event,
            captured_date=date(2026, 12, 12),
            object_key=f"v2/patrol/{prefix}/2026/12/12/{event}.jpg",
            storage_profile_id=uuid4(), byte_size=size,
        ))
