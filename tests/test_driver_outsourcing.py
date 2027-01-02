import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.contracts import WorkWindow
from app.attendance.services.calculator import calculate
from app.core.config import get_settings
from app.models.entities import ClientCompany, ClientServiceContract, DriverLicense
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_driver_mobile import DASH, configure, submit


def test_extra_before_after_and_break():
    start = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)
    end = start + timedelta(hours=9)
    w = WorkWindow(
        uuid4(),
        uuid4(),
        start.date(),
        "UTC",
        None,
        None,
        "fixed",
        True,
        None,
        start,
        end,
        None,
        None,
        None,
        None,
        480,
        60,
        0,
    )
    args = dict(check_in=start - timedelta(minutes=90), check_out=end + timedelta(minutes=195))
    policy = dict(driver_location={"mode": "free"}, overtime_enabled=True, driver_outsourcing=True)
    assert calculate(w, **args, policy=policy).overtime_minutes == 285
    rest = [(start - timedelta(minutes=30), start + timedelta(minutes=20))]
    assert calculate(w, **args, policy=policy, breaks=rest).overtime_minutes == 255
    assert (
        calculate(w, **args, policy=policy | {"driver_outsourcing": False}).overtime_minutes == 195
    )


def test_outsourcing(client, seed, enrolled_employee, monkeypatch):
    worker = enrolled_employee
    me = worker["headers"]
    org = seed["org"].id
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="hr82@example.com", roles=["hr_admin"])
    root = f"/api/v1/driver/organizations/{org}"
    url = root + "/outsourcing"
    employee, office = UUID(worker["employee_id"]), UUID(worker["office_id"])
    company, contract = uuid4(), uuid4()
    today = datetime.now(ZoneInfo(seed["org"].timezone)).date()
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)
    asyncio.run(configure(seed, worker, unscheduled=True))

    async def setup():
        async with AsyncSession(engine) as db:
            db.add(ClientCompany(id=company, organization_id=org, name="Example", code="SYN"))
            await db.flush()
            db.add(
                ClientServiceContract(
                    id=contract,
                    organization_id=org,
                    client_company_id=company,
                    office_id=office,
                    service_line="driver",
                    start_date=today,
                )
            )
            db.add(
                DriverLicense(
                    employee_id=employee,
                    organization_id=org,
                    category="Direksi",
                    license_class="A",
                    expires_on=today + timedelta(days=60),
                    document=b"fixture",
                )
            )
            await db.commit()

    asyncio.run(setup())
    assert client.get(url, headers=me).status_code == 403
    assert client.put(url, headers=hr).status_code == 403
    assert client.put(url, headers=admin).status_code == 409
    boss = secondary_headers(client, seed, email="boss82@example.com", roles=["supervisor"])
    other = secondary_headers(client, seed, email="other82@example.com", roles=["supervisor"])
    pic = secondary_headers(client, seed, email="pic82@example.com", roles=["client_viewer"])

    async def ids():
        from sqlalchemy import select

        from app.models.entities import User

        async with AsyncSession(engine) as db:
            return {email: str(key) for key, email in await db.execute(select(User.id, User.email))}

    users = asyncio.run(ids())
    member = root + f"/clients/{company}/members/" + users["pic82@example.com"]
    assert client.put(member + "?role=main", headers=hr).status_code == 200
    policy = dict(
        bko_approval=True,
        rate=20000,
        overtime_rate=30000,
        supervisor=users["boss82@example.com"],
        cutoff=today.day,
        classes=["A"],
        positions=2,
        effective=str(today),
        reason="Kontrak awal",
        version=0,
    )
    path = url + "/contracts/" + str(contract)
    assert client.put(path, headers=hr, json=policy | {"supervisor": None}).status_code == 422
    invalid = policy | {"supervisor": users["pic82@example.com"]}
    assert client.put(path, headers=hr, json=invalid).status_code == 403
    assert client.put(path, headers=hr, json=policy).status_code == 200
    assert client.put(path, headers=hr, json=policy).status_code == 409
    plan = dict(
        employee_id=str(employee),
        contract_ids=[str(contract)],
        start_date=str(today),
        work_mode="flexible",
    )
    assert client.post(root + "/placements", headers=hr, json=plan).status_code == 201
    assert client.get(url, headers=hr).json()["contracts"][0]["filled"] == 1
    result = client.put(url, headers=admin)
    assert result.status_code == 200, result.text
    assert (
        client.post(root + "/placements", headers=hr, json=plan | {"reserve": True}).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/driver/orders", headers=hr, params={"office_id": str(office)}
        ).status_code
        == 403
    )
    assert client.get(DASH, headers=me).json()["outsourcing"]
    async def check_worker():
        from datetime import time
        from sqlalchemy import select
        from app.driver.operations import process
        from app.models.entities import (Organization, Office, PolicyNotice, DriverFile,
            Shift, ShiftScheduleWeek, EmployeeDailyShift)

        async with AsyncSession(engine) as db:
            tenant = await db.get(Organization, org)
            site = await db.get(Office,office)
            start = datetime.combine(today,time(8), ZoneInfo(site.timezone))
            shift = Shift(organization_id=org, office_id=office, name="Test", code="TEST85",
                start_time=time(8),end_time=time(16))
            db.add(shift)
            await db.flush()
            db.add(EmployeeDailyShift(organization_id=org,employee_id=employee,work_date=today,
                shift_id=shift.id))
            db.add(ShiftScheduleWeek(organization_id=org,office_id=office,
                week_start=today-timedelta(days=today.weekday()),status="published"))
            await db.flush()
            # Transaction-local, synthetic role in the isolated PostgreSQL fixture only.
            from sqlalchemy import text
            from app.security.database_roles import TABLES, WORKER, permissions

            role = "driver_worker_" + uuid4().hex
            await db.execute(text(f"CREATE ROLE {role} NOLOGIN"))
            await db.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                names = sorted(
                    table for table in TABLES
                    if privilege in dict(permissions(table)).get(WORKER, [])
                    and table in DriverFile.metadata.tables
                )
                await db.execute(text(f"GRANT {privilege} ON {','.join(names)} TO {role}"))
            await db.execute(text(f"SET LOCAL ROLE {role}"))

            async def count():
                return len(list(await db.scalars(select(PolicyNotice).where(
                    PolicyNotice.event.like("driver-in:%")))))
            from app.driver.files import lock_draft
            from app.driver.portal import main_users

            async with AsyncSession(engine) as competing:
                assert await lock_draft(competing, contract, wait=True)
                assert not await lock_draft(db, contract, wait=False)
            with monkeypatch.context() as flags:
                flags.setattr(get_settings(), "client_portal_enabled", False)
                assert not await main_users(db, org, str(company), office)
            for delay,expected in [(14,0),(15,1),(30,2),(60,4),(61,4)]:
                await process(db,tenant,start+timedelta(minutes=delay))
                assert await count()==expected
            with monkeypatch.context() as flags:
                flags.setattr(get_settings(), "client_documents_enabled", False)
                await process(db, tenant, start + timedelta(days=1))
                assert not await db.scalar(select(DriverFile.id))
            for _ in range(2):
                await process(db,tenant,start+timedelta(days=1))
            draft = (await db.scalars(select(DriverFile))).one()
            assert draft.data["rows"][0][-2:] == ["08:00–16:00", "—"]
            assert draft.data["unresolved"] == 1
            assert draft.data["pending_days"] == {f"{employee}/{today}": f"{draft.data['rows'][0][1]} · {today}"}
            assert draft.state=="draft"
            await db.execute(text("RESET ROLE"))
            from app.core.exceptions import ConflictError
            from app.driver.files import snapshot
            from app.models.entities import LeaveRequest
            import pytest

            db.add(LeaveRequest(organization_id=org, employee_id=employee, leave_type="sick",
                                start_date=today, end_date=today, days=1, status="pending"))
            await db.flush()
            agreement = await db.get(ClientServiceContract, contract)
            with pytest.raises(ConflictError):
                await snapshot(db, agreement, today, today, [f"{employee}/{today}"])
            await db.rollback()

    asyncio.run(check_worker())
    record = submit(client, me, "check_in")["attendance_id"]
    endpoint = "/api/v1/driver/activity"
    body = dict(attendance_id=record, action="start", version=0)
    assert (
        client.post(endpoint, headers=me, json=body | {"attendance_id": str(uuid4())}).status_code
        == 403
    )
    async def change_expiry(day):
        async with AsyncSession(engine) as db:
            document = await db.get(DriverLicense, employee)
            document.expires_on = day
            await db.commit()

    asyncio.run(change_expiry(today - timedelta(days=1)))
    blocked = client.post(endpoint, headers=me, json=body)
    assert blocked.status_code == 409 and "SIM" in blocked.text
    standby = client.get(DASH, headers=me).json()
    assert not standby["eligible"] and standby["action"] == "check_out"
    assert not client.get("/api/v1/driver/portal", headers=pic).json()["drivers"][0]["eligible_to_drive"]
    asyncio.run(change_expiry(today + timedelta(days=60)))
    response = client.post(endpoint, headers=me, json=body)
    assert response.status_code == 200, response.text
    day = client.get(DASH, headers=me).json()
    assert (
        day["status"] == "working" and not day["trips_available"] and day["action"] == "check_out"
    )
    viewer = client.get("/api/v1/driver/portal", headers=pic).json()["drivers"][0]
    assert viewer["eligible_to_drive"] is True
    assert viewer["work_minutes"] == viewer["duty_minutes"] + viewer["standby_minutes"]
    assert "license_class" not in viewer and "document" not in viewer
    assert client.post(endpoint, headers=me, json=body).status_code == 409
    assert (
        client.post(
            endpoint, headers=me, json=body | {"action": "finish", "version": 1}
        ).status_code
        == 200
    )
    assert client.post(endpoint, headers=me, json=body | {"version": 2}).status_code == 200
    submit(client, me, "check_out")
    assert client.post(endpoint, headers=me, json=body | {"version": 3}).status_code == 409
    import base64
    import io
    import os

    from PIL import Image

    monkeypatch.setattr(
        get_settings(), "driver_document_key", base64.b64encode(os.urandom(32)).decode()
    )
    image = io.BytesIO()
    Image.new("RGB", (96, 96)).save(image, "PNG")
    renewal = dict(
        license_class="A",
        number="TEST-ONLY",
        expires_on=str(today + timedelta(days=90)),
        photo=base64.b64encode(image.getvalue()).decode(),
    )
    assert client.post("/api/v1/driver/renewal", headers=me, json=renewal).status_code == 200
    check = root + "/renewals/" + str(employee)
    assert client.get(check, headers=pic).status_code == 403
    details = client.get(check, headers=hr).json()
    assert details["number"] == "TEST-ONLY"
    assert (
        client.post(check, headers=hr, json=dict(id=details["id"], approve=True)).status_code == 200
    )
    assert client.get(check, headers=hr).status_code == 409
    files = "/api/v1/driver/files"
    assert client.get(files, headers=other).status_code == 403
    assert client.get(files, headers=me).status_code == 403
    assert client.get("/api/v1/driver/monitor", headers=other).json()["drivers"] == []
    monitor = "/api/v1/driver/monitor"

    async def set_candidate():
        from app.models.entities import AttendanceRecord
        async with AsyncSession(engine) as db:
            row = await db.get(AttendanceRecord, UUID(record))
            # A synthetic check-in/check-out spans seconds. Supply the corresponding
            # work interval as well as the eligible minutes under review.
            row.actual_check_out = row.actual_check_in + timedelta(minutes=90)
            row.actual_work_minutes = 90
            row.overtime_minutes = 30
            await db.commit()

    asyncio.run(set_candidate())
    overtime = "/api/v1/reports/overtime/" + record
    candidate = dict(minutes=30, reason="Penugasan tambahan")
    result = client.post(overtime, headers=me, json=dict(candidate, action="request"))
    assert result.status_code == 200, result.text
    review = dict(candidate, action="cutoff_review")
    assert client.post(overtime, headers=boss, json=review).status_code == 403
    assert client.post(overtime, headers=hr, json=review | {"reason": ""}).status_code == 422
    assert client.get(monitor, headers=hr).json()["overtime"][0]["action"] == "cutoff_review"
    assert client.post(overtime, headers=hr, json=review).status_code == 200
    assert client.post(overtime, headers=hr, json=review).status_code == 409
    # A new assignment must not redirect the original contract's verification queue.
    from app.driver import scope
    original_reviewers = scope.for_organization

    async def transferred(*args, **kwargs):
        reviewers = await original_reviewers(*args, **kwargs)
        new_contract = str(uuid4())
        reviewers.assignments[office, employee] = new_contract
        reviewers.contracts[new_contract] = UUID(users["other82@example.com"])
        return reviewers

    with monkeypatch.context() as changed:
        changed.setattr(scope, "for_organization", transferred)
        assert client.get(monitor, headers=boss).json()["overtime"][0]["action"] == "verify"
        assert not client.get(monitor, headers=other).json()["overtime"]
    assert client.post(overtime, headers=boss, json=dict(candidate, action="verify")).status_code == 200
    assert client.post(overtime, headers=hr, json=dict(candidate, action="approve")).status_code == 200
    assert client.get(monitor, headers=other).json()["clients"] == []
    chosen = {"client_id": str(company)}
    view = client.get(monitor, headers=boss, params=chosen).json()
    assert [item["id"] for item in view["clients"]] == [str(company)]
    assert [item["id"] for item in view["drivers"]] == [str(employee)]
    unrelated = {"client_id": str(uuid4())}
    assert client.get(monitor, headers=boss, params=unrelated).json()["drivers"] == []
    case = dict(kind="complaint", contract=str(contract), employee=str(employee), note="Contoh")
    response = client.post(files + "/requests", headers=pic, json=case)
    assert response.status_code == 201, response.text
    assert client.get(files, headers=boss, params=chosen).json()["files"][0]["id"] == response.json()["id"]
    excluded = client.get(files, headers=boss, params=unrelated).json()
    assert not excluded["files"] and not excluded["contracts"]
    decision = files + "/" + response.json()["id"] + "/decision"
    assert (
        client.post(
            decision, headers=boss, json=dict(action="review", version=1, note="internal")
        ).status_code
        == 200
    )
    assert "internal" not in client.get(files, headers=pic).text
    assert (
        client.post(
            decision, headers=hr, json=dict(action="close", version=2, note="selesai")
        ).status_code
        == 200
    )
    monkeypatch.setattr(
        "app.driver.files.utcnow", lambda: datetime.now(timezone.utc) + timedelta(days=1)
    )
    body = dict(contract=str(contract), end=str(today))
    response = client.post(files + "/timesheet", headers=hr, json=body)
    assert response.status_code == 201, response.text
    doc = files + "/" + response.json()["id"]
    assert client.post(files + "/timesheet", headers=hr, json=body).status_code == 409
    assert client.get(doc + "/export?fmt=pdf", headers=pic).status_code == 403
    for index, (headers, action) in enumerate(
        [
            (boss, "verify"),
            (hr, "validate"),
            (pic, "return"),
            (hr, "revise"),
            (boss, "verify"),
            (hr, "validate"),
            (pic, "confirm"),
        ]
    ):
        response = client.post(
            doc + "/decision",
            headers=headers,
            json=dict(action=action, version=index + 1, note="cek"),
        )
        assert response.status_code == 200, response.text
    assert response.json()["state"] == "locked"
    assert "estimate" not in client.get(files, headers=pic).text
    assert "estimate" in client.get(files, headers=hr).text
    assert client.get(doc + "/export?fmt=pdf", headers=pic).content.startswith(b"%PDF")
    assert client.get(doc + "/export?fmt=xlsx", headers=pic).content.startswith(b"PK")
    correction = dict(version=8, action="correct", note="Perbaikan data dinas")
    assert client.post(doc + "/decision", headers=pic, json=correction).status_code == 403
    assert client.post(doc + "/decision", headers=hr, json=correction).status_code == 409

    async def amend():
        from app.models.entities import AttendanceRecord

        async with AsyncSession(engine) as db:
            row = await db.get(AttendanceRecord, UUID(record))
            row.driver_activities = dict(row.driver_activities or {}, travel=True)
            await db.commit()

    asyncio.run(amend())
    revised = client.post(doc + "/decision", headers=hr, json=correction)
    assert revised.status_code == 200, revised.text
    assert client.post(doc + "/decision", headers=hr, json=correction).status_code == 409
    new_doc = files + "/" + revised.json()["id"]
    assert client.get(new_doc + "/export?fmt=pdf", headers=pic).status_code == 403
    for version, (headers, action) in enumerate([(boss,"verify"),(hr,"validate"),(pic,"confirm")],1):
        result = client.post(new_doc+"/decision",headers=headers,json=dict(version=version,action=action))
        assert result.status_code == 200, result.text
    states = {i["id"]:i["state"] for i in client.get(files, headers=pic).json()["files"]}
    assert states[doc.split("/")[-1]] == "superseded"
    assert states[revised.json()["id"]] == "locked"
    async def audit_chain():
        from sqlalchemy import select

        from app.models.entities import AuditLog

        original = UUID(doc.split("/")[-1])
        replacement = UUID(revised.json()["id"])
        async with AsyncSession(engine) as db:
            rows = list(await db.scalars(select(AuditLog).where(
                AuditLog.organization_id == org,
                AuditLog.resource_id.in_([original, replacement]),
                AuditLog.resource_type == "driver_file",
            )))
        exports = [r for r in rows if r.action == "driver.file_export"]
        assert {r.after_data["format"] for r in exports} == {"pdf", "xlsx"}
        assert all(r.resource_id == original and r.after_data["version"] == 8 for r in exports)
        changed = next(r for r in rows if r.action == "driver.file_correct")
        assert changed.resource_id == replacement and changed.after_data["replaces"] == str(original)
        prior = next(r for r in rows if r.action == "driver.file_superseded")
        assert prior.resource_id == original and prior.after_data["replacement"] == str(replacement)
        assert prior.before_data["version"] == 8

    asyncio.run(audit_chain())
    other_person,post_id=uuid4(),uuid4()
    duty_day=today+timedelta(days=2)
    start=datetime.combine(duty_day,datetime.min.time(),ZoneInfo(seed["org"].timezone))+timedelta(hours=8)
    end=start+timedelta(hours=8)
    async def roster_setup():
        from app.models.entities import Employee,EmployeeOffice,RosterPost,RosterAssignment
        async with AsyncSession(engine) as db:
            db.add(Employee(id=other_person,organization_id=org,employee_number="DRV85",full_name="Contoh B",service_line="driver"))
            db.add(RosterPost(id=post_id,organization_id=org,office_id=office,name="Lokasi",code="D85",service_line="driver"))
            await db.flush()
            db.add(EmployeeOffice(organization_id=org,employee_id=other_person,office_id=office,is_primary=True))
            db.add(DriverLicense(organization_id=org,employee_id=other_person,category="Direksi",license_class="A",
                expires_on=duty_day,document=b"fixture"))
            db.add(RosterAssignment(organization_id=org,employee_id=employee,office_id=office,post_id=post_id,
                duty_date=duty_day,service_line="driver",planned_start=start,planned_end=end))
            await db.commit()
    asyncio.run(roster_setup())
    assert client.post(root+"/placements",headers=hr,json=plan|{"employee_id":str(other_person)}).status_code==201
    assert client.put(path,headers=hr,json=policy|{"version":1,"positions":1}).status_code==409
    bko=dict(office_id=str(office),post_id=str(post_id),duty_date=str(duty_day),planned_start=start.isoformat(),
        planned_end=end.isoformat(),replacement_employee_id=str(other_person),replaces_employee_id=str(employee),
        reason="internal BKO",idempotency_key=str(uuid4()))
    assert client.post("/api/v1/roster/bko",headers=hr,json=bko).status_code==409
    with monkeypatch.context() as clock:
        clock.setattr("app.driver.portal.utcnow", lambda: start)
        drivers = client.get("/api/v1/driver/portal", headers=pic).json()["drivers"]
        scheduled = next(d for d in drivers if d["employee_id"] == str(employee))
        assert datetime.fromisoformat(scheduled["schedule"][0]["start"]) == start

    shift_id = uuid4()

    async def previous_shift(minutes_before):
        from app.models.entities import EmployeeDailyShift, Office, Shift
        async with AsyncSession(engine) as db:
            zone = ZoneInfo((await db.get(Office, office)).timezone)
            finish = (start - timedelta(minutes=minutes_before)).astimezone(zone)
            shift = await db.get(Shift, shift_id)
            if not shift:
                begin = finish - timedelta(hours=12)
                shift = Shift(id=shift_id, organization_id=org, office_id=office,
                              name="Night", code="BKO-N", start_time=begin.time(),
                              end_time=finish.time(), crosses_midnight=begin.date() != finish.date())
                db.add(shift)
                await db.flush()
                db.add(EmployeeDailyShift(organization_id=org, employee_id=other_person,
                                          work_date=begin.date(), shift_id=shift.id))
            shift.end_time = finish.time()
            await db.commit()

    for gap in (-30, 0, 479):
        asyncio.run(previous_shift(gap))
        conflict = client.post(files + "/bko", headers=hr, json=bko)
        assert conflict.status_code == 409, conflict.text
        assert "antarshift" in conflict.text
    asyncio.run(previous_shift(480))
    proposal=client.post(files+"/bko",headers=hr,json=bko)
    assert proposal.status_code==201,proposal.text
    assert "internal BKO" not in client.get(files,headers=pic).text
    bko_decision=files+"/"+proposal.json()["id"]+"/decision"
    assert client.post(bko_decision,headers=hr,json=dict(action="accept",version=1)).status_code==403
    assert client.post(bko_decision,headers=pic,json=dict(action="accept",version=1)).status_code==200
    # Recheck changes to the roster between PIC approval and assignment.
    async def next_duty(gap):
        from app.models.entities import RosterAssignment
        async with AsyncSession(engine) as db:
            next_start = end + timedelta(minutes=gap)
            row = await db.get(RosterAssignment, next_id)
            if not row:
                row = RosterAssignment(id=next_id, organization_id=org, employee_id=other_person,
                    office_id=office, post_id=post_id, service_line="driver")
                db.add(row)
            row.duty_date = next_start.date()
            row.planned_start = next_start
            row.planned_end = next_start + timedelta(hours=8)
            await db.commit()

    next_id = uuid4()
    asyncio.run(next_duty(479))
    assert client.post(bko_decision, headers=hr, json=dict(action="assign", version=2)).status_code == 409
    asyncio.run(next_duty(480))
    assigned=client.post(bko_decision,headers=hr,json=dict(action="assign",version=2))
    assert assigned.status_code==200,assigned.text
    assert client.post(bko_decision,headers=hr,json=dict(action="assign",version=2)).status_code==409
    delegation = f"?role=operations&delegate_from={today}&delegate_until={today}"
    assert client.put(member + delegation, headers=hr).status_code == 200
    assert client.get(files, headers=pic).json()["role"] == "main"

    async def expire():
        async with AsyncSession(engine) as db:
            c = await db.get(ClientServiceContract, contract)
            c.end_date = today
            await db.commit()

    asyncio.run(expire())
    monkeypatch.setattr(
        "app.driver.portal.utcnow", lambda: datetime.now(timezone.utc) + timedelta(days=1)
    )
    portal = client.get("/api/v1/driver/portal", headers=pic)
    assert portal.status_code == 200, portal.text
    assert portal.json()["drivers"] == [] and portal.json()["role"] == "operations"
    assert client.get(doc + "/export?fmt=pdf", headers=pic).status_code == 200
    monkeypatch.setattr(
        "app.driver.portal.utcnow", lambda: datetime.now(timezone.utc) + timedelta(days=31)
    )
    assert client.get(doc + "/export?fmt=pdf", headers=pic).status_code == 403


def test_estimate_excludes_unconfirmed_extra_time():
    from app.driver.files import service_estimate

    rates = {"rate": 20000, "overtime_rate": 30000}
    assert service_estimate([(540, 60, 30, rates)]) == 175000
    assert service_estimate([(540, 60, 0, rates)]) == 160000
    assert service_estimate([(540, 60, 0, None)]) is None
    assert service_estimate([]) is None


def test_capacity_by_effective_date():
    from datetime import date
    from app.driver.capacity import overflow

    start, next_day = date(2026,1,1), date(2026,1,2)
    rules = [{"effective": str(start), "positions": 1}]
    assert overflow(rules, [(start,start),(next_day,None)], start) is None
    assert overflow(rules, [(start,None),(next_day,None)], start) == next_day
    assert overflow([], [(start,None)], start) == start
    assert overflow([{"effective":str(start),"positions":2},
        {"effective":str(next_day),"positions":1}], [(start,None)]*2, start) == next_day


def test_contract_cutoff_changes_and_frozen_rates():
    from datetime import date
    from types import SimpleNamespace
    from app.driver.files import period
    from app.driver.outsourcing import entry_policy
    from app.phase6.driver_overtime import cutoff_due

    c = SimpleNamespace(start_date=date(2026, 1, 1), end_date=None, driver_policies=[
        dict(version=1, cutoff=25, effective="2026-01-01", rate=100),
        dict(version=2, cutoff=25, effective="2026-01-01", rate=200),
    ])
    row = SimpleNamespace(attendance_date=c.start_date, policy_snapshot={"driver_terms": {"version": 1}})
    assert entry_policy(c, row)["rate"] == 100
    assert not cutoff_due(c, row, date(2026, 1, 24))
    assert cutoff_due(c, row, date(2026, 1, 25))
    for cutoff in (20, 28, 31):
        c.driver_policies[2:] = [dict(version=3, cutoff=cutoff, effective="2026-02-01")]
        assert period(c, date(2026, 2, min(cutoff, 28))) == date(2026, 1, 26)
