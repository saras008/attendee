import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, AuditLog
from tests.conftest import auth_headers, engine, secondary_headers

JAKARTA = ZoneInfo("Asia/Jakarta")


def _create_office(client, headers, org_id):
    response = client.post(
        f"/api/v1/offices?organization_id={org_id}",
        headers=headers,
        json={
            "name": "Laporan Office",
            "code": "LAP" + uuid.uuid4().hex[:5].upper(),
            "latitude": 0.0,
            "longitude": 0.0,
            "geofence_radius": 100,
            "timezone": "Asia/Jakarta",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_employee(client, headers, org_id, offices=None):
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=headers,
        json={
            "employee_number": "LAP-" + suffix.upper(),
            "full_name": f"Laporan Employee {suffix}",
            **({"office_ids": offices, "primary_office_id": offices[0]} if offices else {}),
            "email": f"laporan-{suffix}@example.com",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _seed_attendance(org_id, employee_id, office_id, workday: date, status="late"):
    async def insert():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            now = datetime.now(timezone.utc)
            db.add(AttendanceRecord(
                organization_id=org_id,
                employee_id=employee_id,
                office_id=office_id,
                attendance_type="check_in",
                status="active",
                occurred_at=now,
                received_at=now,
                idempotency_key=uuid.uuid4().hex,
                latitude=0.0001,
                longitude=0.0001,
                gps_accuracy=10.0,
                source="online",
                verification_metadata={"geofence_status": "inside"},
                policy_snapshot={"geofence_radius_meters": 100},
                attendance_date=workday,
                actual_check_in=now,
                attendance_status=status,
                late_minutes=15,
                early_departure_minutes=0,
                actual_work_minutes=465,
                overtime_minutes=0,
                approval_status="not_required",
            ))
            await db.commit()

    asyncio.run(insert())


def test_report_modes_are_backend_determined(client, seed):
    admin_headers = auth_headers(client)
    admin_permissions = client.get("/api/v1/auth/permissions", headers=admin_headers).json()
    assert admin_permissions["reports_modes"] == ["monitoring", "rekap", "tata-kelola"]
    assert admin_permissions["reports_monitoring_source"] == "summary"

    hr_headers = secondary_headers(client, seed, email="reports.hr@example.com", roles=["hr_admin"])
    hr_permissions = client.get("/api/v1/auth/permissions", headers=hr_headers).json()
    assert hr_permissions["reports_modes"] == ["monitoring", "rekap"]
    assert hr_permissions["reports_monitoring_source"] == "summary"

    from tests.test_client_portal import _client_account, _office
    site = _office(client, seed, "REKAP-MODES")
    client_headers, user = _client_account(client, seed, site, "reports.client@example.com")
    assert client.get("/api/v1/auth/permissions", headers=client_headers).json()["reports_modes"] == []
    result = client.post("/api/v1/client-portal/admin/customers", headers=admin_headers, json={
        "name": "Mode customer", "code": "MODE", "user_ids": [user],
        "contracts": [{"office_id": site["id"], "service_line": "security",
                       "start_date": datetime.now(JAKARTA).date().isoformat()}],
    })
    assert result.status_code == 201, result.text
    client_permissions = client.get("/api/v1/auth/permissions", headers=client_headers).json()
    assert client_permissions["reports_modes"] == ["monitoring", "rekap"]
    assert client_permissions["reports_monitoring_source"] == "client_portal"

    employee_headers = secondary_headers(client, seed, email="reports.employee@example.com", roles=["employee"])
    employee_permissions = client.get("/api/v1/auth/permissions", headers=employee_headers).json()
    assert employee_permissions["reports_modes"] == []
    assert employee_permissions["reports_monitoring_source"] is None


def test_attendance_report_grouping_scope_and_csv_export(client, seed):
    admin_headers = auth_headers(client)
    org_id = seed["org"].id
    workday = datetime.now(JAKARTA).date()
    office = _create_office(client, admin_headers, org_id)
    employee = _create_employee(client, admin_headers, org_id)
    _seed_attendance(org_id, employee["id"], office["id"], workday)

    params = {
        "date_from": workday.isoformat(),
        "date_to": workday.isoformat(),
        "group_by": "day",
    }
    response = client.get("/api/v1/reports/attendance", params=params, headers=admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["group_by"] == "day"
    assert body["rows"][0]["key"] == workday.isoformat()
    assert body["rows"][0]["metrics"]["present"] == 0
    assert body["rows"][0]["metrics"]["late"] == 1
    assert body["rows"][0]["metrics"]["late_minutes_total"] == 15
    assert body["summary"]["total"] == 1
    assert body["summary"]["total_present"] == 1
    assert body["summary"]["punctuality_rate"] == 0
    assert body["summary"]["average_late_minutes"] == 15

    export = client.get("/api/v1/reports/attendance/export", params=params, headers=admin_headers)
    assert export.status_code == 200, export.text
    assert "text/csv" in export.headers["content-type"]
    assert "attachment;" in export.headers["content-disposition"]
    assert export.text.startswith("\ufeff")
    assert "Pengelompokan,Kunci,Label,total,present,late" in export.text
    assert workday.isoformat() in export.text

    from io import BytesIO
    from openpyxl import load_workbook
    detail = client.get("/api/v1/reports/attendance", headers=admin_headers,
                        params={**params, "include_detail": True}).json()["detail"]
    assert detail["people"][0]["late"] == 1
    assert detail["entries"][0]["code"] == "T"
    download = client.get("/api/v1/reports/attendance/export", headers=admin_headers,
                          params={**params, "format": "xlsx"})
    assert download.status_code == 200
    book = load_workbook(BytesIO(download.content))
    assert book["Matriks Kehadiran"]["C4"].value == "T"
    assert book["Keterlambatan"]["N4"].value == 15
    assert book["Detail Kehadiran"]["C4"].value.date() == workday
    assert book["Rekap Personel"].freeze_panes == "C4"

    async def audit_actions():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            rows = (await db.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == org_id)
            )).all()
            return set(rows)

    actions = asyncio.run(audit_actions())
    assert "reports.attendance_viewed" in actions
    assert "reports.attendance_exported" in actions


def test_attendance_report_enforces_role_and_scope(client, seed):
    admin_headers = auth_headers(client)
    params = {"date_from": datetime.now(JAKARTA).date().isoformat()}

    client_headers = secondary_headers(client, seed, email="rekap.client@example.com", roles=["client_viewer"])
    assert client.get("/api/v1/reports/attendance", params=params, headers=client_headers).status_code == 403
    assert client.get("/api/v1/reports/attendance/export", params=params, headers=client_headers).status_code == 403

    employee_headers = secondary_headers(client, seed, email="rekap.employee@example.com", roles=["employee"])
    assert client.get("/api/v1/reports/attendance", params=params, headers=employee_headers).status_code == 403

    other_office = _create_office(client, admin_headers, seed["other"].id)
    hr_headers = secondary_headers(client, seed, email="rekap.hr@example.com", roles=["hr_admin"])
    for scope in ({"office_id": other_office["id"]}, {"organization_id": str(seed["other"].id)}):
        denied = client.get("/api/v1/reports/attendance/export", params={**params, **scope}, headers=hr_headers)
        assert denied.status_code == 403
        assert "content-disposition" not in denied.headers
        assert "text/csv" not in denied.headers.get("content-type", "")
    assert client.get(
        "/api/v1/reports/attendance",
        params={**params, "office_id": other_office["id"]},
        headers=hr_headers,
    ).status_code == 403
    assert client.get(
        "/api/v1/reports/attendance",
        params={**params, "organization_id": str(seed["other"].id)},
        headers=hr_headers,
    ).status_code == 403

    today = datetime.now(JAKARTA).date()
    too_long = client.get(
        "/api/v1/reports/attendance",
        params={"date_from": (today - timedelta(days=100)).isoformat(), "date_to": today.isoformat()},
        headers=admin_headers,
    )
    assert too_long.status_code == 422


def test_rekap_office_scope_and_filtered_pending(client, seed):
    admin = auth_headers(client)
    org = seed["org"].id
    a, b = [_create_office(client, admin, org)["id"] for _ in range(2)]
    employee = _create_employee(client, admin, org, [a, b])
    today = datetime.now(JAKARTA).date()
    _seed_attendance(org, employee["id"], a, today, "pending_review")
    _seed_attendance(org, employee["id"], b, today - timedelta(days=1))
    headers = secondary_headers(
        client, seed, email="office.rekap@example.com", roles=["office_admin"], office_id=a,
    )
    path = "/api/v1/reports/attendance"
    params = {"group_by": "office", "date_from": (today - timedelta(days=1)).isoformat()}
    result = client.get(path, headers=headers, params=params)
    assert result.status_code == 200, result.text
    assert [row["key"] for row in result.json()["rows"]] == [a]
    expanded = client.get(path, headers=headers, params={**params, "include_detail": True}).json()
    assert [e["code"] for e in expanded["detail"]["entries"]] == ["P"]
    entry = expanded["detail"]["entries"][0]
    assert "payroll" not in entry
    ops = "/api/v1/reports/operations"
    assert client.get(ops, headers=headers, params={"office_id": b}).status_code == 403
    assert client.get(ops, headers=headers, params={"organization_id": str(seed["other"].id)}).status_code == 403
    restricted = client.get(path, headers=headers, params={
        **params, "include_detail": True, "attendance_status": "late",
    }).json()
    assert not restricted["detail"]["entries"] and not restricted["detail"]["people"]
    from io import BytesIO
    from openpyxl import load_workbook
    workbook = load_workbook(BytesIO(client.get(
        path + "/export", headers=headers, params={**params, "format": "xlsx"},
    ).content))
    assert workbook["Detail Kehadiran"].max_row == 4
    assert workbook["Detail Kehadiran"]["K4"].value == "Perlu tinjauan"
    assert result.json()["summary"]["pending_review"] == 1
    csv = client.get(path + "/export", headers=headers, params=params)
    assert csv.status_code == 200 and a in csv.text and b not in csv.text
    filtered = client.get(path, headers=headers, params={"attendance_status": "present"})
    assert filtered.json()["summary"]["pending_review"] == 0
    assert filtered.json()["rows"] == []
    for route in (path, path + "/export"):
        for key in ("attendance_status", "approval_status"):
            assert client.get(route, headers=headers, params={key: "invalid"}).status_code == 422


def test_contract_rekap_has_aggregate_columns_only(client, seed):
    from tests.test_client_portal import _client_account, _office

    site = _office(client, seed, "REKAP-CONTRACT")
    headers, user = _client_account(client, seed, site, "contract.rekap@example.com")
    today = datetime.now(JAKARTA).date()
    result = client.post("/api/v1/client-portal/admin/customers", headers=auth_headers(client), json={
        "name": "Rekap customer", "code": "REKAP", "user_ids": [user],
        "contracts": [{"office_id": site["id"], "service_line": "security", "start_date": today.isoformat()}],
    })
    assert result.status_code == 201, result.text
    employee = _create_employee(client, auth_headers(client), seed["org"].id)
    _seed_attendance(seed["org"].id, employee["id"], site["id"], today)
    path = "/api/v1/reports/attendance"
    result = client.get(path, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["rows"] == []  # no linked assignment
    assert "work_minutes" not in result.json()["summary"]

    async def link_record():
        from app.models.entities import RosterAssignment, RosterPost
        async with AsyncSession(engine) as db:
            record = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == employee["id"]))
            post = RosterPost(organization_id=seed["org"].id, office_id=site["id"], name="Rekap", code="REKAP")
            db.add(post)
            await db.flush()
            db.add(RosterAssignment(
                organization_id=seed["org"].id, office_id=site["id"], employee_id=employee["id"],
                post_id=post.id, duty_date=today, planned_start=record.actual_check_in,
                planned_end=record.actual_check_in + timedelta(hours=8), service_line="security",
                attendance_record_id=record.id, status="checked_in",
            ))
            await db.commit()

    asyncio.run(link_record())
    result = client.get(path, headers=headers)
    assert result.json()["summary"]["total_present"] == 1
    assert "work_minutes" not in result.json()["rows"][0]["metrics"]
    operations = client.get("/api/v1/reports/operations", headers=headers).json()
    assert operations["bko"] == [] and operations["services"][0]["present"] == 1
    assert "overtime" not in operations["services"][0]
    overview = client.get("/api/v1/client-portal/overview", headers=headers).json()
    assert not overview["on_duty"] and not overview["roster"] and not overview["patrol_logs"]
    assert client.get(path, headers=headers, params={"group_by": "employee"}).status_code == 403
    export = client.get(path + "/export", headers=headers)
    assert export.status_code == 200
    assert "work_minutes" not in export.text and "approved" not in export.text
    from io import BytesIO
    from openpyxl import load_workbook
    aggregate = client.get(path + "/export?format=xlsx", headers=headers)
    book = load_workbook(BytesIO(aggregate.content))
    assert book.sheetnames == ["Ringkasan", "Agregat", "Definisi KPI"]
    assert client.get(path + "?include_detail=true", headers=headers).json()["detail"] is None


    # Same office, separate service. The second client cannot see the security record.
    cleaning, second_user = _client_account(client, seed, site, "clean.rekap@example.com")

    def add_customer(code, user_id, line):
        response = client.post("/api/v1/client-portal/admin/customers", headers=auth_headers(client), json={
            "name": code, "code": code, "user_ids": [user_id],
            "contracts": [{"office_id": site["id"], "service_line": line, "start_date": today.isoformat()}],
        })
        assert response.status_code == 201

    add_customer("CLEAN", second_user, "cleaning")
    assert client.get(path, headers=cleaning).json()["rows"] == []
    assert client.get(path, headers=headers).json()["summary"]["total_present"] == 1
    # Same service and site with no customer link on the duty must fail closed.
    third, third_user = _client_account(client, seed, site, "overlap.rekap@example.com")
    add_customer("OVERLAP", third_user, "security")
    for actor in (headers, third):
        for route in (path, path + "/export", path + "/export?format=xlsx", "/api/v1/client-portal/overview",
                      "/api/v1/reports/operations"):
            assert client.get(route, headers=actor).status_code == 403
    assert client.get(path, headers=cleaning).status_code == 200


def test_report_rights_by_role():
    from types import SimpleNamespace
    from app.phase6.report_modes import report_permissions
    from app.permissions.context import TenantContext

    for role in ("super_admin", "hr_admin", "auditor", "office_admin", "supervisor",
                 "bujp_admin", "korlap", "squad_leader", "client_viewer", "employee"):
        ctx = TenantContext(user=SimpleNamespace(), roles={role}, employee_office_ids={uuid.uuid4()})
        rights = report_permissions(ctx)
        assert rights["reports.governance"] == (role == "super_admin")
        assert rights["reports.export"] == (role not in {"employee", "korlap", "squad_leader"})
        assert rights["reports.personal_detail"] == (role not in {"employee", "client_viewer", "squad_leader"})


def test_rekap_fixed_calendar_overnight_holiday_and_no_basis(client, seed):
    from datetime import time
    from app.models.entities import CompanyHoliday, EmployeeScheduleAssignment, WorkSchedule, WorkScheduleDay

    headers = auth_headers(client)
    org = seed["org"].id
    office = _create_office(client, headers, org)
    person = _create_employee(client, headers, org, [office["id"]])
    day = datetime.now(JAKARTA).date() - timedelta(days=10)

    async def assign():
        async with AsyncSession(engine) as db:
            schedule = WorkSchedule(
                organization_id=org, name="Malam", code="FIX", schedule_type="fixed",
                effective_from=day, effective_until=day + timedelta(days=7), timezone="Asia/Jakarta",
            )
            db.add(schedule)
            await db.flush()
            db.add_all([
                EmployeeScheduleAssignment(
                    organization_id=org, employee_id=person["id"], schedule_id=schedule.id,
                    effective_from=day, effective_until=day + timedelta(days=7),
                ),
                WorkScheduleDay(
                    organization_id=org, schedule_id=schedule.id, weekday=day.weekday(),
                    start_time=time(19), end_time=time(7),
                ),
                CompanyHoliday(organization_id=org, holiday_date=day + timedelta(days=7), name="Libur"),
            ])
            await db.commit()

    params = {"employee_id": person["id"], "date_from": day.isoformat()}
    path = "/api/v1/reports/attendance"
    assert client.get(path, headers=headers, params=params).json()["summary"]["attendance_rate"] is None
    asyncio.run(assign())
    response = client.get(path, headers=headers, params=params)
    assert response.status_code == 200, response.text
    summary = response.json()["summary"]
    assert summary["expected"] == summary["absent"] == 1
    assert summary["attendance_rate"] == 0
    view = client.get(path, headers=headers, params={**params, "include_detail": True}).json()["detail"]
    by_date = {entry["date"]: entry for entry in view["entries"]}
    assert by_date[day.isoformat()]["code"] == "A"
    assert by_date[day.isoformat()]["end"].startswith((day + timedelta(days=1)).isoformat())
    assert by_date[(day + timedelta(days=7)).isoformat()]["code"] == "L"

def test_workbook_always_writes_external_text_as_string():
    from io import BytesIO
    from openpyxl import load_workbook
    from app.phase6.report_excel import render
    payload = {
        "date_from": date.today(), "date_to": date.today(), "summary": {"total": 1},
        "rows": [{"label": "=1+1", "metrics": {"total": 1}}],
        "metric_definitions": {}, "generated_at": datetime.now(timezone.utc),
    }
    sheet = load_workbook(BytesIO(render(payload, {})))["Agregat"]
    assert sheet["A4"].data_type == "s" and sheet["A4"].value == "=1+1"
    assert sheet["B4"].data_type == "n"

def test_overtime_decision_scope(client, seed):
    admin = auth_headers(client)
    org = seed["org"].id
    office = _create_office(client, admin, org)["id"]
    employee = _create_employee(client, admin, org, [office])["id"]
    today = datetime.now(JAKARTA).date()
    _seed_attendance(org, employee, office, today)

    async def finish():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == employee))
            row.actual_check_out = row.actual_check_in + timedelta(hours=9)
            row.scheduled_check_out = row.actual_check_in + timedelta(hours=8)
            row.overtime_minutes = 50
            await db.commit()
            return row.id

    path = f"/api/v1/reports/overtime/{asyncio.run(finish())}"
    hr = secondary_headers(client, seed, email="ot@example.com", roles=["hr_admin"])
    auditor = secondary_headers(client, seed, email="read@example.com", roles=["auditor"])

    def post(headers, action, minutes):
        return client.post(path, headers=headers, json=dict(action=action, minutes=minutes))

    assert post(auditor, "request", 40).status_code == 403
    assert post(admin, "request", 51).status_code in (400, 422)
    assert post(admin, "request", 45).status_code == 200
    assert post(admin, "approve", 40).status_code == 403
    assert post(hr, "approve", 46).status_code in (400, 422)
    assert post(hr, "approve", 40).status_code == 200
    assert post(hr, "reject", 0).status_code == 409
    data = client.get("/api/v1/reports/attendance?include_detail=true", headers=admin).json()
    entry = next(e for e in data["detail"]["entries"] if e["person"] == employee)
    assert [entry[k] for k in ("extra", "overtime", "requested", "approved", "payroll")] == [60, 50, 45, 40, 40]
    assert entry["approver"]


def test_report_multiple_duties_and_bko(client, seed, enrolled_employee, monkeypatch):
    from app.biometrics.services.pipeline import get_face_pipeline
    client.app.dependency_overrides.pop(get_face_pipeline, None)
    admin = auth_headers(client)
    org = seed["org"].id
    office = enrolled_employee["office_id"]
    emp = enrolled_employee["employee_id"]
    other = _create_employee(client, admin, org, [office])["id"]
    now = datetime.now(timezone.utc)
    today = now.astimezone(JAKARTA).date()
    post = client.post("/api/v1/roster/posts", headers=admin, json=dict(
        office_id=office, name="Gerbang", code="G1", service_line="security", require_handover_for_checkout=False))
    assert post.status_code == 201, post.text
    base = dict(post_id=post.json()["id"], office_id=office, duty_date=str(today))
    def assign(person, start, end):
        return client.post("/api/v1/roster/assignments", headers=admin, json=dict(
            **base, employee_id=person, planned_start=start.isoformat(), planned_end=end.isoformat()))
    start = now - timedelta(minutes=10)
    first = assign(emp, start - timedelta(hours=4), start)
    assert first.status_code == 201, first.text
    assert assign(emp, start - timedelta(minutes=1), now).status_code == 409
    end = start + timedelta(hours=4)
    second = assign(emp, start, end)
    assert second.status_code == 201, second.text
    _seed_attendance(org, emp, office, today)

    async def complete_first():
        from app.models.entities import RosterAssignment
        async with AsyncSession(engine) as db:
            row = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == emp))
            duty = await db.get(RosterAssignment, uuid.UUID(first.json()["id"]))
            row.actual_check_in = duty.planned_start
            row.actual_check_out = duty.planned_end
            row.roster_assignment_id = duty.id
            duty.attendance_record_id = row.id
            duty.status = "checked_out"
            await db.commit()
    asyncio.run(complete_first())
    headers = enrolled_employee["headers"]
    session = client.post("/api/v1/attendance/sessions", json={"event_type":"check_in"}, headers=headers).json()
    result = client.post("/api/v1/attendance/check-in", headers=headers, json=dict(
        session_id=session["id"], session_token=session["session_token"], latitude=-6.2, longitude=106.8,
        gps_accuracy_meters=10, device_timestamp=datetime.now(timezone.utc).isoformat(),
        idempotency_key="second-duty-test-001"))
    assert result.status_code in (200, 201), result.text
    ops = "/api/v1/reports/operations?office_id=" + office
    data = client.get(ops, headers=admin).json()["services"][0]
    assert (data["people"], data["scheduled"], data["present"]) == (1, 2, 2), result.json()
    details = client.get("/api/v1/reports/attendance?include_detail=true", headers=admin).json()["detail"]
    assert {e["assignment_id"] for e in details["entries"] if e["person"] == emp} == {
        first.json()["id"], second.json()["id"]}
    person = next(p for p in details["people"] if p["id"] == emp)
    assert person["matched"] == person["present"] == 2
    assert person["worked_days"] == 1
    assert person["work_minutes"] == sum(
        e["actual"] or 0 for e in details["entries"] if e["person"] == emp
    )
    # The third duty can begin tomorrow, including across a month or year boundary.
    relief_date = end.astimezone(JAKARTA).date()
    base["duty_date"] = str(relief_date)
    # Read the report on the day the relief duty begins, never for a future period.
    monkeypatch.setattr("app.phase6.reports.local_today", lambda: relief_date)
    ops += f"&date_from={today}&date_to={relief_date}"
    assert assign(emp, end, end + timedelta(hours=1)).status_code == 201
    result = client.post("/api/v1/roster/bko", headers=admin, json=dict(
        **base, replaces_employee_id=emp, replacement_employee_id=other, reason="Cuti mendadak",
        planned_start=end.isoformat(), planned_end=(end + timedelta(hours=1)).isoformat(),
        idempotency_key="replace-test-001"))
    assert result.status_code == 201, result.text
    data = client.get(ops, headers=admin).json()
    assert data["services"][0]["scheduled"] == 3
    assert data["services"][0]["replacements"] == 1
    assert data["bko"][0]["kind"] == "Pengganti"

    confirm = "/api/v1/reports/bko/" + data["bko"][0]["id"] + "/confirm"
    hr = secondary_headers(client, seed, email="bko.hr@example.com", roles=["hr_admin"])
    assert client.post(confirm, headers=admin).status_code == 403
    assert client.post(confirm, headers=hr).status_code == 200
    assert client.post(confirm, headers=hr).status_code == 409
    assert client.get(ops, headers=hr).json()["bko"][0]["confirmed"]
