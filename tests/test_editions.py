import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.entities import AttendanceRecord, ReportFile, RosterAssignment, RosterPost
from app.phase6 import report_files
from tests.conftest import auth_headers, secondary_headers, engine
from tests.test_reports_api import _create_employee, _create_office, _seed_attendance

DOC = "/api/v1/reports/editions"
FILES = "/api/v1/reports/files"
factory = async_sessionmaker(engine, expire_on_commit=False)


def test_editions(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="reviewer4@example.com", roles=["hr_admin"])
    org = seed["org"].id
    office = _create_office(client, admin, org)["id"]
    employee = _create_employee(client, admin, org, [office])["id"]
    day = datetime.now(ZoneInfo("Asia/Jakarta")).date() - timedelta(days=2)
    period = dict(office_id=office, date_from=str(day), date_to=str(day))
    _seed_attendance(org, employee, office, day)
    doc = client.post(DOC, headers=admin, json=period).json()
    path = DOC + "/" + doc["id"]
    assert client.post(DOC, headers=admin, json=period).status_code == 409
    assert client.post(path, headers=admin, json=dict(action="validate", version=1)).status_code == 409
    assert client.get(path+"/checks", headers=admin).json()["blockers"]

    async def seed_roster():
        async with AsyncSession(engine) as db:
            a = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == employee))
            post = RosterPost(organization_id=org, office_id=office, name="Pintu", code="P1")
            db.add(post)
            await db.flush()
            start = datetime.combine(day, datetime.min.time(), timezone.utc)
            a.scheduled_check_in = start
            a.actual_check_in = start + timedelta(minutes=15)
            a.scheduled_check_out = a.actual_check_out = start + timedelta(hours=8)
            db.add(RosterAssignment(organization_id=org, office_id=office, employee_id=employee,
                post_id=post.id, service_line="security", duty_date=day, planned_start=start,
                planned_end=a.actual_check_out, attendance_record_id=a.id, status="checked_out"))
            await db.commit()

    asyncio.run(seed_roster())

    def step(action, headers, code=200, note=""):
        nonlocal doc
        res = client.post(path, headers=headers, json=dict(action=action, version=doc["version"], note=note))
        assert res.status_code == code, res.text
        if code == 200:
            doc = res.json()

    step("validate", admin)
    step("submit", admin)
    step("return", hr, 422)
    step("return", hr, note="Cek ulang")
    step("validate", admin)
    step("submit", admin)
    step("review", admin)
    step("approve", admin, 403)
    step("approve", hr)
    async def change(minutes):
        async with factory() as db, db.begin():
            a = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == employee))
            a.late_minutes = minutes
    asyncio.run(change(16))
    step("lock", hr, 409)
    asyncio.run(change(15))
    step("lock", hr)
    async def locked():
        import pytest
        from app.phase6.periods import require_open
        from app.core.exceptions import ConflictError
        async with factory() as db:
            with pytest.raises(ConflictError):
                await require_open(db, office, day)
    asyncio.run(locked())
    step("publish", hr)
    assert doc["state"] == "published"
    files = []
    for kind in ("pdf", "xlsx"):
        response = client.post(FILES, headers=admin, json=dict(office_id=office, edition_id=doc["id"], kind=kind))
        assert response.status_code == 202, response.text
        files.append(FILES + "/" + response.json()["id"])
    step("reopen", hr, 403, "Koreksi")
    for url, magic in zip(files, (b"%PDF", b"PK")):
        asyncio.run(report_files.run_once(factory))
        assert client.get(url, headers=hr).status_code == 403
        response = client.get(url, headers=admin)
        assert response.content.startswith(magic), response.text[:150] if response.status_code != 200 else "format"
    step("reopen", admin, note="Koreksi baru")
    assert doc["revision"] == 2 and doc["state"] == "draft"
    history = client.get(DOC, headers=admin, params={"office_id": office}).json()
    assert [d["state"] for d in history["items"]] == ["draft", "archived"]

    archived = history["items"][1]
    job = client.post(FILES, headers=admin, json=dict(office_id=office, edition_id=archived["id"], kind="pdf"))
    asyncio.run(report_files.run_once(factory))
    assert client.get(FILES+"/"+job.json()["id"], headers=admin).content == client.get(files[0], headers=admin).content
    async def expire():
        async with factory() as db, db.begin():
            for job in await db.scalars(select(ReportFile)):
                job.expires = datetime.now(timezone.utc) - timedelta(seconds=1)
        await report_files.run_once(factory)
        async with factory() as db:
            assert not any(await db.scalars(select(ReportFile.content)))

    asyncio.run(expire())
    assert client.get(files[0], headers=admin).status_code == 409


def test_long_export_and_roles(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="hr4@example.com", roles=["hr_admin"])
    auditor = secondary_headers(client, seed, email="audit4@example.com", roles=["auditor"])
    office = _create_office(client, admin, seed["org"].id)["id"]
    other = _create_office(client, admin, seed["other"].id)["id"]
    local = secondary_headers(client, seed, email="local4@example.com", roles=["office_admin"], office_id=office)
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    period = dict(office_id=office, date_from=str(today-timedelta(days=150)), date_to=str(today))
    assert client.post(DOC, headers=admin, json=period).status_code == 422
    assert client.get(DOC, headers=hr, params={"office_id": other}).status_code == 403
    assert client.post(FILES, headers=local, json={**period, "office_id": other, "kind":"csv"}).status_code == 403
    job = client.post(FILES, headers=hr, json={**period, "kind":"csv"})
    assert job.status_code == 202
    asyncio.run(report_files.run_once(factory))
    assert "Pengelompokan" in client.get(FILES + "/" + job.json()["id"], headers=hr).text
    period.update(date_from=str(today), payroll=True)
    assert client.post(DOC, headers=auditor, json=period).status_code == 403
    assert client.post(DOC, headers=local, json=period).status_code == 403
    assert client.post(DOC, headers=hr, json=period).status_code == 201
    assert not client.get(DOC, headers=local, params={"office_id":office}).json()["items"]


def test_payroll_blockers_and_revoked_scope(client, seed):
    from app.models.entities import BkoAssignment, ReportOvertimeRequest, EmployeeOffice, User
    from sqlalchemy import delete
    admin = auth_headers(client)
    org = seed["org"].id
    office = _create_office(client, admin, org)["id"]
    person = _create_employee(client, admin, org, [office])["id"]
    local = secondary_headers(client, seed, email="exports4@example.com", roles=["office_admin"], office_id=office)
    day = datetime.now(ZoneInfo("Asia/Jakarta")).date() - timedelta(days=2)
    _seed_attendance(org, person, office, day)
    period = dict(office_id=office, date_from=str(day), date_to=str(day))

    async def setup():
        async with factory() as db, db.begin():
            user = await db.scalar(select(User.id).where(User.organization_id == org))
            record = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == person))
            post = RosterPost(organization_id=org, office_id=office, name="Uji BKO", code="BKO4")
            db.add(post)
            await db.flush()
            start = datetime.combine(day, datetime.min.time(), timezone.utc)
            end = start + timedelta(hours=8)
            record.scheduled_check_in = record.actual_check_in = start
            record.scheduled_check_out = end
            record.actual_check_out = end + timedelta(minutes=45)
            record.overtime_minutes = 45
            duty = dict(organization_id=org, office_id=office, post_id=post.id, duty_date=day,
                        planned_start=start, planned_end=end)
            bko = BkoAssignment(**duty, replacement_employee_id=person, created_by=user,
                                reason="Tambahan", idempotency_key="bko4-test")
            db.add(bko)
            await db.flush()
            db.add(RosterAssignment(**duty, employee_id=person, service_line="security", status="checked_out",
                                    attendance_record_id=record.id, bko_assignment_id=bko.id))
            db.add(ReportOvertimeRequest(record_id=record.id, requested_by=user, requested_minutes=45))

    asyncio.run(setup())
    doc = client.post(DOC, headers=admin, json={**period,"payroll":True}).json()
    checks = client.get(DOC+"/"+doc["id"]+"/checks", headers=admin).json()
    costs = {item["message"]: item["targets"] for item in checks["discrepancies"]}
    assert costs["BKO belum dikonfirmasi"] == costs["Lembur belum diputuskan"] == ["payroll", "billing"]
    regular = client.post(DOC, headers=admin, json=period).json()
    path = DOC + "/" + regular["id"] + "/checks"
    local_view = client.get(path, headers=local).json()
    assert "Lembur belum diputuskan" not in local_view["blockers"]
    assert all("payroll" not in item["targets"] for item in local_view["discrepancies"])
    assert any(item["targets"] == ["billing"] for item in local_view["discrepancies"])
    assert client.get(DOC + "/" + doc["id"] + "/checks", headers=local).status_code == 403
    assert "BKO belum dikonfirmasi" in checks["blockers"]
    assert "Lembur belum diputuskan" in checks["blockers"]
    assert client.post(DOC+"/"+doc["id"], headers=admin, json=dict(action="validate",version=1)).status_code == 409
    export = client.post(FILES, headers=local, json={**period,"kind":"xlsx"})
    url = FILES + "/" + export.json()["id"]
    asyncio.run(report_files.run_once(factory))
    assert client.get(url, headers=local).content.startswith(b"PK")

    async def revoke():
        async with factory() as db, db.begin():
            await db.execute(delete(EmployeeOffice).where(EmployeeOffice.employee_id == person))
    asyncio.run(revoke())
    assert client.get(url, headers=local).status_code == 403

