import asyncio
import hashlib
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from uuid import UUID

import pyzipper
from cryptography.fernet import Fernet
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.backups import api, worker
from app.models.entities import (
    AttendanceEvidenceArtifact,
    AttendanceRecord,
    AuditLog,
    ClientCompany,
    ClientServiceContract,
    PhotoBackup,
    RosterAssignment,
    RosterPost,
)
from app.phase6.photos import storage
from app.services import storage_profile_service as profiles
from tests.conftest import auth_headers, engine
from tests.test_reports_api import _create_employee, _create_office, _seed_attendance


def test_backup_flow(client, seed, monkeypatch):
    h = auth_headers(client)
    org = seed["org"].id
    site = UUID(_create_office(client, h, org)["id"])
    person = UUID(_create_employee(client, h, org, [str(site)])["id"])
    day = date(2026, 1, 1)
    _seed_attendance(org, person, site, day)
    base = "/api/v1/reports/backups"
    assert client.get(base + "/options", headers=h).status_code == 403
    cfg = worker.cfg
    monkeypatch.setattr(cfg, "backup_users", {seed["admin"].id})
    monkeypatch.setattr(cfg, "photo_export_key", Fernet.generate_key().decode())
    monkeypatch.setattr(worker, "Session", async_sessionmaker(engine, expire_on_commit=False))
    monkeypatch.setattr(
        profiles, "env_target", lambda: profiles.StorageTarget(backend="s3", bucket="test")
    )
    buf = BytesIO()
    Image.new("RGB", (100, 100), "navy").save(buf, "PNG")
    data = buf.getvalue()
    objects = {"source.png": data}
    monkeypatch.setattr(storage, "client", lambda t: SimpleNamespace(head_bucket=lambda **kw: None))
    monkeypatch.setattr(storage, "stream", lambda t, k: BytesIO(objects[k]))
    monkeypatch.setattr(storage, "write", lambda t, k, f: objects.update({k: f.read()}))
    monkeypatch.setattr(storage, "remove", lambda t, k: objects.pop(k, None))

    async def setup():
        async with worker.Session.begin() as db:
            customer = ClientCompany(organization_id=org, code="TEST", name="Klien")
            post = RosterPost(organization_id=org, office_id=site, code="T", name="Test")
            db.add_all([customer, post])
            await db.flush()
            a = await db.scalar(select(AttendanceRecord))
            now = datetime.now(UTC)
            db.add_all(
                [
                    ClientServiceContract(
                        organization_id=org,
                        client_company_id=customer.id,
                        office_id=site,
                        service_line="security",
                        start_date=day,
                    ),
                    RosterAssignment(
                        organization_id=org,
                        office_id=site,
                        employee_id=person,
                        post_id=post.id,
                        duty_date=day,
                        planned_start=now,
                        planned_end=now + timedelta(hours=8),
                        attendance_record_id=a.id,
                    ),
                    AttendanceEvidenceArtifact(
                        organization_id=org,
                        employee_id=person,
                        attendance_record_id=a.id,
                        storage_key="source.png",
                        storage_backend="s3",
                        byte_size=len(data),
                        artifact_type="clock_out_selfie",
                        captured_at=datetime(2026, 1, 2, tzinfo=UTC),
                        server_received_at=now,
                        retention_expires_at=now + timedelta(hours=2),
                    ),
                ]
            )
            return str(customer.id)

    customer = asyncio.run(setup())
    q = {
        "organization": str(org),
        "client": customer,
        "office": str(site),
        "start": str(day),
        "end": str(day),
        "categories": ["attendance", "cleaning", "issue", "patrol"],
    }

    def preview(**changes):
        return client.post(base + "/preview", headers=h, json={**q, **changes})

    assert preview(end="2026-01-08").status_code == 422
    assert preview(end="2026-01-07").json()["count"] == 1
    assert preview(organization=str(seed["other"].id)).status_code == 403
    assert preview(categories=["patrol"]).json()["count"] == 0
    p = preview().json()
    assert p["count"] == 1
    assert p["size"] == len(data)

    def start():
        return client.post(
            base, headers=h, json=q, params={"token": p["token"], "confirmed": True}
        ).json()["id"]

    key = start()
    assert asyncio.run(worker.run())
    history = client.get(base, headers=h).json()
    assert history[0]["state"] == "ready", history
    assert start() == key
    path = f"{base}/{key}"
    blob = client.get(path + "/parts/0", headers=h).content
    assert hashlib.sha256(blob).hexdigest() in client.get(path + "/checksums", headers=h).text
    assert client.post(path + "/passwords", headers=h).status_code == 403

    async def verify(*a, **kw):
        assert kw["mandatory"]

    monkeypatch.setattr(api, "require_export_verification", verify)
    pw = next(iter(client.post(path + "/passwords", headers=h).json().values()))
    with pyzipper.AESZipFile(BytesIO(blob)) as z:
        z.setpassword(pw.encode())
        assert z.read(next(n for n in z.namelist() if "/2026-01-01/Absensi/" in n)) == data
        assert hashlib.sha256(data).hexdigest().encode() in z.read("manifest.csv")
    assert client.post(path + "/actions/delete", headers=h).status_code == 200
    asyncio.run(worker.cleanup())
    assert objects == {"source.png": data}
    assert client.get(path + "/parts/0", headers=h).status_code == 409

    async def audited():
        async with worker.Session() as db:
            assert not (await db.get(PhotoBackup, UUID(key))).parts
            return set(await db.scalars(select(AuditLog.action)))

    assert {"backup.download", "backup.reveal", "backup.delete"} <= asyncio.run(audited())

    # A second duty, shared area photos and a patrol without a route.
    from app.models.entities import (
        CleaningActivity,
        CleaningArea,
        CleaningAreaAssignment,
        Employee,
        GuardCheckpoint,
        PatrolScan,
    )

    async def other_categories():
        async with worker.Session.begin() as db:
            actor = seed["admin"].id
            (await db.get(Employee, person)).user_id = actor
            common = {"organization_id": org, "office_id": site}
            now = datetime.now(UTC)
            area = CleaningArea(**common, code="X", name="Lobi", created_by=actor)
            checkpoint = GuardCheckpoint(**common, code="CP", name="Pos", qr_token_hash="synthetic")
            duty = RosterAssignment(
                **common,
                employee_id=person,
                post_id=await db.scalar(select(RosterPost.id)),
                duty_date=day,
                service_line="cleaning",
                planned_start=now,
                planned_end=now + timedelta(hours=1),
            )
            db.add_all(
                [
                    area,
                    duty,
                    checkpoint,
                    ClientServiceContract(
                        **common,
                        client_company_id=UUID(customer),
                        service_line="cleaning",
                        start_date=day,
                    ),
                ]
            )
            await db.flush()
            db.add(
                PatrolScan(
                    **common,
                    checkpoint_id=checkpoint.id,
                    employee_id=person,
                    scan_method="qr",
                    finding_status="normal",
                    geofence_status="inside",
                    photo_storage_key="source.png",
                    photo_storage_backend="s3",
                    photo_byte_size=len(data),
                    scanned_at=datetime(2026, 1, 1, tzinfo=UTC),
                    idempotency_key="scan",
                )
            )
            assignment = CleaningAreaAssignment(
                **common,
                cleaning_area_id=area.id,
                roster_assignment_id=duty.id,
                planned_start=now,
                planned_end=now + timedelta(hours=1),
                created_by=actor,
            )
            db.add(assignment)
            await db.flush()
            for kind in ("photo", "issue"):
                db.add(
                    CleaningActivity(
                        organization_id=org,
                        area_assignment_id=assignment.id,
                        activity_type=kind,
                        actor_user_id=actor,
                        idempotency_key=kind,
                        payload={
                            "photo_phase": "before",
                            "photo": {
                                "backend": "s3",
                                "byte_size": len(data),
                                "storage_key": "bad.png" if kind == "issue" else "source.png",
                            },
                        },
                    )
                )

    monkeypatch.setattr(cfg, "patrol_photo_retention_days", None)
    asyncio.run(other_categories())
    assert preview(categories=["issue", "cleaning"], office=None).json()["count"] == 2
    monkeypatch.setattr(cfg, "backup_total_bytes", 3 * len(data))
    assert preview().status_code == 422
    monkeypatch.setattr(cfg, "backup_total_bytes", 5000000000)
    monkeypatch.setattr(cfg, "backup_part_bytes", 5900)
    objects["bad.png"] = b"invalid"
    p = preview().json()
    assert p["count"] == 4
    assert p["size"] == 4 * len(data) == sum(item["size"] for item in p["stats"].values())
    key = start()
    original = worker.commit_part

    async def interrupt(*args):
        await original(*args)
        raise worker.LostLease()

    monkeypatch.setattr(worker, "commit_part", interrupt)
    asyncio.run(worker.run())
    first = next(k for k in objects if k.startswith("backups/"))

    async def advance():
        async with worker.Session.begin() as db:
            j = await db.get(PhotoBackup, UUID(key))
            assert j.cursor_index == 1
            j.heartbeat -= timedelta(hours=1)

    asyncio.run(advance())
    monkeypatch.setattr(worker, "commit_part", original)
    asyncio.run(worker.run())
    assert first in objects
    path = f"{base}/{key}"
    assert client.get(path + "/parts/0", headers=h).status_code == 409
    assert client.post(path + "/actions/partial", headers=h).status_code == 200
    history = client.get(base, headers=h).json()[0]
    assert history["state"] == "partial" and history["failures"] == 1
    assert len(history["parts"]) >= 2
    assert all(part["size"] <= 5900 for part in history["parts"])
    monkeypatch.setattr(cfg, "backup_users", set())
    assert client.get(path + "/parts/0", headers=h).status_code == 403
    monkeypatch.setattr(cfg, "backup_users", {seed["admin"].id})

    async def expire():
        async with worker.Session.begin() as db:
            j = await db.get(PhotoBackup, UUID(key))
            j.expires = datetime.now(UTC) - timedelta(seconds=1)

    asyncio.run(expire())
    asyncio.run(worker.cleanup())
    assert not any(k.startswith("backups/") for k in objects)

    async def shared():
        async with worker.Session.begin() as db:
            second = ClientCompany(organization_id=org, code="OTHER", name="Other")
            db.add(second)
            await db.flush()
            db.add(
                ClientServiceContract(
                    organization_id=org,
                    client_company_id=second.id,
                    office_id=site,
                    service_line="security",
                    start_date=day,
                )
            )

    asyncio.run(shared())
    ambiguous = preview(categories=["attendance"]).json()
    assert ambiguous["ambiguous"] and ambiguous["count"] == 0


def test_transient_storage_retry(monkeypatch):
    from botocore.exceptions import EndpointConnectionError

    attempts = []

    def fetch(target, row):
        attempts.append(1)
        if len(attempts) < 4:
            raise EndpointConnectionError(endpoint_url="https://invalid.test")
        return b"ok"

    async def delay(_):
        pass

    monkeypatch.setattr(worker, "fetch", fetch)
    monkeypatch.setattr(worker.cfg, "backup_retries", 3)
    monkeypatch.setattr(worker.asyncio, "sleep", delay)
    assert asyncio.run(worker.retrieve(None, {})) == b"ok"
    assert len(attempts) == 4


def test_hr_backup_respects_grant_and_owner(monkeypatch):
    from uuid import uuid4

    from app.backups.scope import allowed
    from app.permissions.context import RoleGrantInfo, TenantContext

    actor = SimpleNamespace(id=uuid4(), is_active=True, deleted_at=None)
    org, office = uuid4(), uuid4()
    ctx = TenantContext(
        user=actor, roles={"hr_admin"}, grants=[RoleGrantInfo("hr_admin", org, office)]
    )
    monkeypatch.setattr(worker.cfg, "backup_users", {actor.id})
    assert allowed(ctx, org, office)
    assert not allowed(ctx, uuid4(), office)
    assert not allowed(ctx, org, uuid4())
    j = SimpleNamespace(requester=uuid4(), organization_id=org, options={"sites": [str(office)]})
    assert not api.visible(ctx, j)
    j.requester = actor.id
    assert api.visible(ctx, j)
    actor.is_active = False
    assert not api.visible(ctx, j)
