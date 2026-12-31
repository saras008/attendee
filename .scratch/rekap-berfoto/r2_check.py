"""Opt-in synthetic R2 test only. Mount into a disposable test container."""

import asyncio
import base64
import json
import logging
import math
import os
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pyzipper
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.attendance.schemas import VersionRules
from app.core.config import get_settings
from app.models import entities as m
from app.phase6.photos import storage, worker
from app.services import storage_profile_service as profiles

DB = "postgresql+asyncpg://postgres@sa-q34-e2e:5432/photo_q34_cases"
if os.environ.get("CHECK_FINAL"):
    DB = DB.replace("photo_q34_cases", "photo_q34_final")
if get_settings().database_url != DB or os.environ["DATABASE_URL"] != DB:
    raise RuntimeError("Disposable photo test database required")
logging.disable(logging.CRITICAL)


async def configure():
    source = create_async_engine(os.environ["PROFILE_SOURCE"])
    async with async_sessionmaker(source)() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        t = await profiles.get_active_target(db)
        assert t.backend == "s3" and t.endpoint_url.endswith(".r2.cloudflarestorage.com")
    await source.dispose()
    profiles.env_target = lambda: replace(t, profile_id=None)
    return profiles.env_target()


async def run_jobs():
    from reportlab import rl_config

    rl_config.useA85 = False
    await configure()
    await asyncio.gather(*[worker.run() for _ in range(int(sys.argv[1]))])


if __name__ == "__main__":
    asyncio.run(run_jobs())
    sys.exit()

from app.services import attendance_evidence_service as aes
from tests.conftest import ADMIN_PASSWORD, auth_headers, engine
from tests.test_reports_api import _create_office


def test_probe(client, seed, employee, monkeypatch):
    target = asyncio.run(configure())
    store = storage.client(target)
    runid = uuid4().hex
    prefix = "photo-test/" + runid + "/"
    print("Q34 run", runid, flush=True)
    monkeypatch.setattr(aes, "server_photo_key", lambda *a, **kw: prefix + uuid4().hex + ".jpg")
    worker.Session = async_sessionmaker(engine, expire_on_commit=False)
    org = seed["org"].id
    h = auth_headers(client)
    base = "/api/v1/reports/photos"
    count = int(os.environ.get("PEOPLE", "3"))
    n = int(os.environ.get("PAIRS", "1"))
    now = lambda: datetime.now(UTC)
    start = now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=5)
    if os.getenv("CHECK_FINAL"):
        start = start.replace(day=1) - timedelta(days=1)
    day = start.date()
    monday = day - timedelta(days=day.weekday())
    out = BytesIO()
    Image.effect_noise((540, 540), 47).convert("RGB").save(out, "JPEG", quality=83)
    frame = base64.b64encode(out.getvalue()).decode()
    offices = [UUID(_create_office(client, h, o)["id"]) for o in (org, seed["other"].id)]

    async def users():
        async with worker.Session.begin() as db:
            db.add(
                m.AttendancePolicyVersion(
                    organization_id=org,
                    series_id=uuid4(),
                    version=1,
                    code="SYNTH",
                    name="Synthetic",
                    effective_from=day,
                    status="active",
                    approval_status="approved",
                    reason="synthetic",
                    rules=VersionRules(
                        biometric_required=False, liveness_required=False
                    ).model_dump(),
                )
            )
            office = UUID(employee["office_id"])
            post = m.RosterPost(organization_id=org, office_id=office, name="Probe", code="PROBE")
            db.add(post)
            await db.flush()

            def duty(eid):
                db.add(
                    m.RosterAssignment(
                        organization_id=org,
                        office_id=office,
                        employee_id=eid,
                        post_id=post.id,
                        duty_date=(now() + timedelta(hours=7)).date(),
                        planned_start=now() - timedelta(minutes=1),
                        planned_end=now() + timedelta(hours=1),
                    )
                )

            duty(UUID(employee["employee_id"]))
            for i in range(3 * n):
                u = m.User(
                    organization_id=org,
                    email=f"probe{i}@example.com",
                    full_name="Synthetic",
                    password_hash=seed["admin"].password_hash,
                )
                db.add(u)
                await db.flush()
                e = m.Employee(
                    organization_id=org,
                    user_id=u.id,
                    employee_number=f"T{i}",
                    full_name="Synthetic",
                )
                db.add(e)
                await db.flush()
                duty(e.id)
                db.add_all(
                    [
                        m.UserRole(
                            user_id=u.id, role_id=seed["roles"]["employee"].id, organization_id=org
                        ),
                        m.EmployeeOffice(
                            employee_id=e.id,
                            office_id=UUID(employee["office_id"]),
                            organization_id=org,
                            is_primary=True,
                        ),
                    ]
                )

    def punch(headers):
        results = []
        for kind in ["check_in", "check_out"]:
            t = time.monotonic()
            r = client.post(
                "/api/v1/attendance/sessions", headers=headers, json={"event_type": kind}
            )
            assert r.status_code == 201, (r.status_code, r.json().get("code"))
            sess = r.json()
            assert sess["requires_selfie"]
            ts = now().isoformat()
            body = {
                "session_id": sess["id"],
                "session_token": sess["session_token"],
                "latitude": -6.2,
                "longitude": 106.8,
                "gps_accuracy_meters": 10,
                "is_mock_location": False,
                "gps_captured_at": ts,
                "device_timestamp": ts,
                "selfie_frame": frame,
                "idempotency_key": uuid4().hex,
                "time_exception_reason": "Pengujian sintetis",
            }
            r = client.post(
                "/api/v1/attendance/" + kind.replace("_", "-"), headers=headers, json=body
            )
            assert r.status_code == 200 and r.json().get("attendance_status") != "rejected", (
                kind,
                r.status_code,
                r.json().get("code"),
                r.json().get("attendance_status"),
                r.json().get("detail"),
            )
            results.append(round(1000 * (time.monotonic() - t), 1))
        return results

    async def setup():
        async with worker.Session.begin() as db:
            photos = list(await db.scalars(select(m.AttendanceEvidenceArtifact)))
            assert len(photos) == 2 and all(
                p.thumbnail_ready and p.storage_backend == "s3" for p in photos
            )
            print("Q34 attendance R2 pair and previews OK", flush=True)
            selections = []
            for o, site in zip((org, seed["other"].id), offices):
                c = m.ClientCompany(organization_id=o, name="Synthetic", code="TEST")
                post = m.RosterPost(organization_id=o, office_id=site, name="Sample", code="TEMP")
                db.add_all([c, post])
                await db.flush()
                db.add(
                    m.ClientServiceContract(
                        organization_id=o,
                        office_id=site,
                        client_company_id=c.id,
                        service_line="security",
                        start_date=day,
                        photo_export=True,
                    )
                )
                selections.append(
                    {
                        "office": str(site),
                        "client": str(c.id),
                        "start": str(monday),
                        "end": str(monday + timedelta(days=6)),
                        "service": "all",
                    }
                )
                employees = [
                    m.Employee(
                        id=uuid4(),
                        organization_id=o,
                        employee_number=f"R{i}",
                        full_name=f"Example {i}",
                    )
                    for i in range(count)
                ]
                db.add_all(employees)
                await db.flush()
                if os.getenv("CHECK_FINAL"):
                    db.add_all(
                        [
                            m.EmployeeOffice(
                                organization_id=o, employee_id=e.id, office_id=site, is_primary=True
                            )
                            for e in employees
                        ]
                    )
                records = [
                    m.AttendanceRecord(
                        id=uuid4(),
                        organization_id=o,
                        employee_id=e.id,
                        office_id=site,
                        attendance_type="check_in",
                        occurred_at=start,
                        actual_check_in=start,
                        actual_check_out=start + timedelta(hours=8),
                        attendance_date=day,
                        approval_status="not_required",
                        scheduled_check_in=start,
                        scheduled_check_out=start + timedelta(hours=8),
                        check_in_status="accepted",
                        check_out_status="accepted",
                        attendance_status="present",
                        idempotency_key=uuid4().hex,
                    )
                    for e in employees
                ]
                db.add_all(records)
                await db.flush()
                for a in records:
                    db.add(
                        m.RosterAssignment(
                            organization_id=o,
                            office_id=site,
                            employee_id=a.employee_id,
                            post_id=post.id,
                            duty_date=day,
                            planned_start=start,
                            planned_end=start + timedelta(hours=8),
                            attendance_record_id=a.id,
                            status="checked_out",
                        )
                    )
                    for p in photos:
                        db.add(
                            m.AttendanceEvidenceArtifact(
                                organization_id=o,
                                employee_id=a.employee_id,
                                attendance_record_id=a.id,
                                storage_key=p.storage_key,
                                storage_backend="s3",
                                artifact_type=p.artifact_type,
                                captured_at=start,
                                server_received_at=now(),
                                thumbnail_ready=True,
                                retention_expires_at=now() + timedelta(hours=1),
                            )
                        )
            return selections

    async def cleanup():
        async with worker.Session() as db:
            for job in await db.scalars(select(m.PhotoExport)):
                for part in job.parts:
                    assert part["key"].startswith(f"reports/{job.organization_id}/{job.id}/")
                    store.delete_object(Bucket=target.bucket, Key=part["key"])
            for job in await db.scalars(select(m.PhotoExport)):
                assert not store.list_objects_v2(
                    Bucket=target.bucket, Prefix=f"reports/{job.organization_id}/{job.id}/"
                ).get("KeyCount")
            total = await db.scalar(
                select(text("count(*)"))
                .select_from(m.AttendanceEvidenceArtifact)
                .where(m.AttendanceEvidenceArtifact.thumbnail_ready.is_(False))
            )
            print("Q34 extra attendance photos", total, flush=True)
        keys = [
            x["Key"]
            for x in store.list_objects_v2(Bucket=target.bucket, Prefix=prefix).get("Contents", [])
        ]
        if keys:
            result = store.delete_objects(
                Bucket=target.bucket, Delete={"Objects": [{"Key": k} for k in keys]}
            )
            assert not result.get("Errors")
        assert not store.list_objects_v2(Bucket=target.bucket, Prefix=prefix).get("KeyCount")
        print("Q34 cleaned", len(keys), flush=True)

    try:
        asyncio.run(users())
        print("Q34 warmup", punch(employee["headers"]), flush=True)
        asyncio.run(worker.previews())
        selections = asyncio.run(setup())
        if os.getenv("CHECK_FINAL"):
            from tests.conftest import secondary_headers
            from tests.test_web_security import AUTH, Authenticator, account

            hr = secondary_headers(client, seed, email="approval@example.com", roles=["hr_admin"])
            q = dict(selections[0], final=True, start=str(day.replace(day=1)), end=str(day))
            docs = "/api/v1/reports/editions"
            doc = client.post(
                docs,
                json={"office_id": q["office"], "date_from": q["start"], "date_to": q["end"]},
                headers=h,
            )
            assert doc.status_code == 201, doc.status_code
            for action in ["validate", "submit", "review", "approve", "lock"]:
                item = doc.json()
                doc = client.post(
                    docs + "/" + item["id"],
                    json={"action": action, "version": item["version"]},
                    headers=hr if action in ("approve", "lock") else h,
                )
                assert doc.status_code == 200, (action, doc.status_code, doc.json().get("detail"))
            print("Q34 verified two-person approval and lock", flush=True)
            login, code, _body = account.__wrapped__(client, seed, monkeypatch)
            f = Authenticator()
            login(onboarding_code=code, proof=f.respond(login(onboarding_code=code).json()))
            login_result = login(proof=f.respond(login().json())).json()
            web = {"Authorization": "Bearer " + login_result["access_token"]}
            pre = client.post(base, json=q, headers=web).json()
            assert pre["photos"] == count * 2
            key = client.post(base + "?confirm=" + pre["token"], json=q, headers=web).json()["id"]
            subprocess.run([sys.executable, __file__, "1"], check=True, timeout=120)
            assert client.get(base + "/verify/" + key).text == "Berlaku"
            path = base + "/" + key + "/parts/0"
            assert client.post(path, headers=web).status_code == 403
            endpoint = AUTH + "web/step-up"
            challenge = client.post(endpoint, headers=web, json={"export_request": True}).json()
            verified = client.post(
                endpoint, headers=web, json={"export_request": True, "proof": f.respond(challenge)}
            )
            assert verified.status_code == 200
            pw = client.post(path, headers=web)
            assert pw.status_code == 200
            assert client.post(path, headers=web).status_code == 403
            data = client.get(path, headers=web)
            assert data.status_code == 200
            with pyzipper.AESZipFile(BytesIO(data.content)) as z:
                z.setpassword(pw.content)
                assert all(z.read(k).startswith(b"%PDF") for k in z.namelist())
                print(
                    "Q34 FINAL QR, web reauth, one-time grant, R2 ZIP verified",
                    len(z.namelist()),
                    flush=True,
                )
            return
        accounts = [
            auth_headers(client, f"probe{i}@example.com", ADMIN_PASSWORD) for i in range(n * 3)
        ]
        for phase in [0, 1, 2]:
            ids = []
            for original in selections[:phase]:
                q = dict(original, service="security" if phase == 2 else "all")
                prev = client.post(base, json=q, headers=h).json()
                assert prev["photos"] == count * 2
                ids.append(
                    client.post(base + "?confirm=" + prev["token"], json=q, headers=h).json()["id"]
                )
            begin = time.monotonic()
            if ids:
                proc = subprocess.Popen([sys.executable, __file__, str(phase)])
                for _ in range(150):
                    if all(
                        client.get(base, params={"office": s["office"]}, headers=h).json()[0][
                            "state"
                        ]
                        == "processing"
                        for s in selections[:phase]
                    ):
                        break
                    assert proc.poll() is None
                    time.sleep(0.1)
                else:
                    raise RuntimeError("No overlap")
            with ThreadPoolExecutor(2) as pool:
                samples = [
                    v
                    for pair in pool.map(punch, accounts[phase * n : (phase + 1) * n])
                    for v in pair
                ]
            print("Q34 samples", phase, json.dumps(samples), flush=True)
            print(
                "Q34 phase",
                phase,
                "events",
                len(samples),
                "median",
                statistics.median(samples),
                "p95",
                sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
                "max",
                max(samples),
                "overlap_at_end",
                bool(ids and proc.poll() is None),
                flush=True,
            )
            if ids:
                print(
                    "Q34 during",
                    [
                        (x["state"], x["progress"])
                        for site in selections[:phase]
                        for x in client.get(
                            base, params={"office": site["office"]}, headers=h
                        ).json()[:1]
                    ],
                    flush=True,
                )
                assert proc.wait(timeout=600) == 0
                print("Q34 export_seconds", round(time.monotonic() - begin, 2), flush=True)

            async def inspect(key):
                async with worker.Session() as db:
                    return await db.get(m.PhotoExport, UUID(key))

            for key in ids:
                job = asyncio.run(inspect(key))
                assert job.state == "ready", job.state
                for i, p in enumerate(job.parts):
                    response = client.get(f"{base}/{key}/parts/{i}", headers=h)
                    assert response.status_code == 200
                    with pyzipper.AESZipFile(BytesIO(response.content)) as z:
                        z.setpassword(storage.cipher().decrypt(p["password"].encode()))
                        assert all(z.read(name).startswith(b"%PDF") for name in z.namelist())
                        print(
                            "Q34 verified",
                            len(z.namelist()),
                            "PDFs",
                            len(response.content),
                            "bytes",
                            flush=True,
                        )
    finally:
        asyncio.run(cleanup())
