import asyncio
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from uuid import UUID

import pytest
import pyzipper
from cryptography.fernet import Fernet
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.entities import (
    AttendanceEvidenceArtifact,
    AttendanceRecord,
    ClientCompany,
    ClientServiceContract,
    PhotoExport,
    RosterAssignment,
    RosterPost,
)
from app.phase6.photos import render, storage, worker
from app.services import storage_profile_service as profiles
from tests.conftest import auth_headers, engine
from tests.test_reports_api import _create_employee, _create_office, _seed_attendance


def test_parts(tmp_path):
    files = []
    for i in range(3):
        f = tmp_path / f"{i}.pdf"
        f.write_bytes(b"0" * 1000)
        files.append(f)
    assert list(render.packages(files, 4100)) == [files[:2], files[2:]]
    assert [
        len(batch) for _, batch in render.pages([{"day": "2026-01-01", "person": "x"}] * 8)
    ] == [7, 1]


def test_photo_export(client, seed, tmp_path, monkeypatch):
    monkeypatch.setattr(worker.cfg, "photo_export_key", Fernet.generate_key().decode())
    monkeypatch.setattr(worker, "Session", async_sessionmaker(engine, expire_on_commit=False))
    monkeypatch.setattr(profiles, "env_target", lambda: profiles.StorageTarget(backend="local"))
    monkeypatch.setattr(worker.cfg, "attendance_evidence_local_dir", str(tmp_path))
    h = auth_headers(client)
    org = seed["org"].id
    office = UUID(_create_office(client, h, org)["id"])
    person = UUID(_create_employee(client, h, org, [str(office)])["id"])
    day = date(2026, 1, 1)
    _seed_attendance(org, person, office, day)
    Image.new("RGB", (90, 90), "navy").save(tmp_path / "test.jpg")

    async def setup():
        async with worker.Session.begin() as db:
            customer = ClientCompany(organization_id=org, code="X", name="Test")
            post = RosterPost(organization_id=org, office_id=office, code="T", name="Test")
            db.add_all([post, customer])
            await db.flush()
            contract = ClientServiceContract(
                organization_id=org,
                client_company_id=customer.id,
                office_id=office,
                service_line="security",
                start_date=day,
            )
            a = await db.scalar(select(AttendanceRecord))
            now = datetime.now(UTC)
            duty = RosterAssignment(
                organization_id=org,
                office_id=office,
                employee_id=person,
                post_id=post.id,
                duty_date=day,
                planned_start=now,
                planned_end=now + timedelta(hours=8),
                attendance_record_id=a.id,
            )
            db.add_all(
                [
                    contract,
                    duty,
                    AttendanceEvidenceArtifact(
                        organization_id=org,
                        employee_id=person,
                        attendance_record_id=a.id,
                        storage_key="test.jpg",
                        artifact_type="clock_in_selfie",
                        captured_at=now,
                        server_received_at=now,
                        retention_expires_at=now + timedelta(hours=1),
                    ),
                ]
            )
            await db.flush()
            return str(contract.id), str(customer.id)

    contract, customer = asyncio.run(setup())
    base = "/api/v1/reports/photos"
    url = f"{base}/permission/{office}/{contract}"
    payload = {
        "office": str(office),
        "client": customer,
        "service": "all",
        "start": str(day),
        "end": "2026-01-31",
    }
    assert client.post(base, json=payload, headers=h).status_code == 403
    assert client.put(url + "?enabled=true", headers=h).status_code == 200
    assert client.post(base, json={**payload, "final": True}, headers=h).status_code == 409
    preview = client.post(base, json=payload, headers=h).json()
    assert preview["photos"] == 1 and preview["missing"] == 1

    def submit():
        return client.post(base + "?confirm=" + preview["token"], json=payload, headers=h).json()[
            "id"
        ]

    key = submit()
    assert submit() == key
    assert client.get(base + "/options", params={"office": str(office)}, headers=h).json()[
        "contracts"
    ][0]["enabled"]
    assert client.post(base + "/" + key + "/cancel", headers=h).json()["state"] == "cancelled"
    assert not asyncio.run(worker.run())
    key = submit()
    asyncio.run(worker.previews())
    assert (tmp_path / "test.jpg.preview.jpg").exists()
    asyncio.run(worker.run())

    async def lookup():
        async with worker.Session() as db:
            return await db.get(PhotoExport, UUID(key))

    j = asyncio.run(lookup())
    assert j.state == "ready"
    history = client.get(base, params={"office": str(office)}, headers=h).json()
    assert history[0]["state"] == "ready"
    assert "password" not in str(history) and "test.jpg" not in str(history)
    assert client.get(base + "/notice", headers=h).json()["id"] == key
    assert j.expires - j.created <= timedelta(hours=1)
    assert submit() == key
    path = base + "/" + key + "/parts/0"
    assert client.post(path, headers=h).status_code == 403
    result = client.get(path, headers=h)
    assert result.status_code == 200
    with pyzipper.AESZipFile(BytesIO(result.content)) as z:
        assert len(z.namelist()) == 2
        with pytest.raises(RuntimeError):
            z.read(z.namelist()[0])
        z.setpassword(storage.cipher().decrypt(j.parts[0]["password"].encode()))
        assert all(z.read(name).startswith(b"%PDF") for name in z.namelist())
    assert client.put(url + "?enabled=false", headers=h).status_code == 200
    assert client.get(path, headers=h).status_code == 403
    assert client.put(url + "?enabled=true", headers=h).status_code == 200
    # A new lock captures the approved rows, independently of live roster edits.
    from app.models.entities import Office, ReportEdition
    from app.phase6.photos.scope import freeze

    async def lock():
        async with worker.Session.begin() as db:
            end = date(2026, 1, 31)
            rows = await freeze(db, await db.get(Office, office), day, end)
            db.add(
                ReportEdition(
                    office_id=office,
                    start=day,
                    end=end,
                    payroll=False,
                    revision=1,
                    state="locked",
                    snapshot={"photo_rows": rows},
                    history=[],
                )
            )

    asyncio.run(lock())
    monkeypatch.setattr(worker.cfg, "photo_verify_url", "https://example.test/verify")
    payload["final"] = True
    preview = client.post(base, json=payload, headers=h).json()
    key = submit()
    monkeypatch.setattr(worker.cfg, "photo_retries", 0)
    (tmp_path / "test.jpg.preview.jpg").unlink()
    asyncio.run(worker.run())
    assert asyncio.run(lookup()).state == "confirm"
    assert client.post(base + "/" + key + "/accept", headers=h).status_code == 200
    asyncio.run(worker.run())
    assert asyncio.run(lookup()).state == "ready"
    assert client.get(base + "/verify/" + key).text == "Berlaku"

    async def expire():
        async with worker.Session.begin() as db:
            item = await db.get(PhotoExport, UUID(key))
            item.expires = datetime.now(UTC) - timedelta(seconds=1)
            edition = await db.get(ReportEdition, item.edition_id)
            edition.state = "archived"

    asyncio.run(expire())
    asyncio.run(worker.cleanup())
    assert asyncio.run(lookup()).state == "expired"
    assert client.get(base + "/verify/" + key).text == "Direvisi"
    assert client.get(base + "/" + key + "/parts/0", headers=h).status_code == 409


def test_ambiguous_contract_and_role_scope():
    from types import SimpleNamespace as NS
    from uuid import uuid4

    from app.core.exceptions import ForbiddenError
    from app.permissions.context import RoleGrantInfo, TenantContext
    from app.phase6.photos.scope import resolve, rights

    day = date.today()
    cs = [NS(id=uuid4(), service_line="driver", start_date=day, end_date=None) for _ in range(2)]
    assert resolve(cs, "driver", day, None) is None
    assert resolve(cs, "driver", day, str(cs[0].id)) is cs[0]
    site = NS(id=uuid4(), organization_id=uuid4(), deleted_at=None)
    ctx = TenantContext(
        user=NS(is_active=True, deleted_at=None),
        roles={"office_admin"},
        grants=[RoleGrantInfo("office_admin", uuid4(), site.id)],
    )
    with pytest.raises(ForbiddenError):
        rights(ctx, site)
    ctx.grants = [RoleGrantInfo("office_admin", site.organization_id, site.id)]
    assert rights(ctx, site) == (False, True)


def test_noisy_thumbnail_stays_under_50_kb():
    image = BytesIO()
    Image.effect_noise((800, 800), 65).save(image, "JPEG", quality=92)
    thumbnail = storage.thumbnail(image.getvalue())
    assert 0 < len(thumbnail) <= 50_000
    with Image.open(BytesIO(thumbnail)) as result:
        result.verify()


def test_r2_upload_reuses_connection_and_skips_bucket_provisioning(monkeypatch):
    from unittest.mock import Mock

    from app.services import attendance_evidence_service as evidence

    factory = Mock()
    monkeypatch.setattr(evidence, "build_s3_client", factory)
    target = profiles.StorageTarget(
        backend="s3", bucket="synthetic", endpoint_url="https://test.r2.cloudflarestorage.com"
    )
    evidence._r2_upload_client.cache_clear()
    try:
        for key in ("in", "out"):
            evidence.put_storage_bytes(
                target=target, storage_key=key, data=b"synthetic", content_type="image/jpeg"
            )
        factory.assert_called_once_with(target)
        factory.return_value.head_bucket.assert_not_called()
        factory.return_value.create_bucket.assert_not_called()
        assert factory.return_value.put_object.call_count == 2
    finally:
        evidence._r2_upload_client.cache_clear()


def test_photo_verification_http_only_for_local_development():
    from app.core.config import get_settings

    local = "http://localhost:3000/api/backend/reports/photos/verify"
    settings = get_settings().model_copy(
        update={"app_env": "development", "photo_verify_url": local}
    )
    assert settings.photo_verify_configured
    settings.photo_verify_url = local.replace("localhost", "example.test")
    assert not settings.photo_verify_configured
    settings.app_env = "production"
    settings.photo_verify_url = local
    assert not settings.photo_verify_configured
    settings.photo_verify_url = "https://portal.example.test/api/backend/reports/photos/verify"
    assert settings.photo_verify_configured
