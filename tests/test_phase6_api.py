import asyncio
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AttendanceEvidenceArtifact,
    AttendanceEvent,
    AttendanceException,
    AttendanceRecord,
    Employee,
    EmployeeDailyShift,
    EmployeeShiftAssignment,
    Office,
    Shift,
    ShiftScheduleWeek,
)
from tests.conftest import auth_headers, engine, secondary_headers


def _create_office(client, headers, org_id):
    response = client.post(
        f"/api/v1/offices?organization_id={org_id}",
        headers=headers,
        json={
            "name": "Web Dashboard Office",
            "code": "WEB" + uuid.uuid4().hex[:5].upper(),
            "latitude": 0.0,
            "longitude": 0.0,
            "geofence_radius": 100,
            "timezone": "Asia/Jakarta",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_employee(client, headers, org_id):
    response = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=headers,
        json={
            "employee_number": "WEB-" + uuid.uuid4().hex[:8].upper(),
            "full_name": f"Dashboard Employee {uuid.uuid4().hex[:8]}",
            "email": f"dash-{uuid.uuid4().hex[:8]}@example.com",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _seed_attendance(org_id, employee_id, office_id, workday: date):
    async def insert():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            now = datetime.now(timezone.utc)
            record = AttendanceRecord(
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
                verification_metadata={
                    "biometric_status": "verified",
                    "liveness_status": "passed",
                    "geofence_status": "inside",
                },
                policy_snapshot={"geofence_radius_meters": 100},
                attendance_date=workday,
                actual_check_in=now,
                attendance_status="present",
                late_minutes=0,
                early_departure_minutes=0,
                actual_work_minutes=480,
                overtime_minutes=0,
                approval_status="not_required",
            )
            db.add(record)
            await db.flush()
            db.add(AttendanceEvent(
                organization_id=org_id, employee_id=employee_id, attendance_record_id=record.id,
                event_type="check_in", event_timestamp=now, server_received_at=now,
                geofence_status="inside", idempotency_key=uuid.uuid4().hex,
            ))
            exception = AttendanceException(
                organization_id=org_id,
                employee_id=employee_id,
                attendance_record_id=record.id,
                code="test_exception",
                severity="warning",
                status="open",
                details={},
            )
            db.add(exception)
            await db.commit()
            return record.id
    return asyncio.run(insert())


def test_dashboard_summary_uses_scoped_office_records_and_local_date(client, seed):
    admin = auth_headers(client)
    org_id = seed["org"].id
    first = _create_office(client, admin, org_id)
    second = _create_office(client, admin, org_id)
    employee = _create_employee(client, admin, org_id)
    for site in (first, second):
        assigned = client.post(
            f"/api/v1/employees/{employee['id']}/offices",
            headers=admin, json={"office_id": site["id"]},
        )
        assert assigned.status_code == 201, assigned.text
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    _seed_attendance(org_id, employee["id"], first["id"], today)
    post = client.post("/api/v1/roster/posts", headers=admin, json={
        "office_id": second["id"], "name": "Summary test", "code": "SUMMARY-TEST", "service_line": "security",
    })
    assert post.status_code == 201, post.text
    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    for day, starts, ends in [
        (today, now - timedelta(hours=1), now + timedelta(hours=2)),
        (today, now + timedelta(hours=3), now + timedelta(hours=4)),
        (today - timedelta(days=7), now - timedelta(days=7, hours=2), now - timedelta(days=7, hours=1)),
    ]:
        roster = client.post("/api/v1/roster/assignments", headers=admin, json={
            "office_id": second["id"], "post_id": post.json()["id"], "employee_id": employee["id"],
            "service_line": "security", "duty_date": day.isoformat(),
            "planned_start": starts.isoformat(), "planned_end": ends.isoformat(),
        })
        assert roster.status_code == 201, roster.text
    url = "/api/v1/admin/dashboard/summary"
    allowed = secondary_headers(
        client, seed, email="summary-office@example.com", roles=["office_admin"], office_id=first["id"],
    )
    for headers, site, expected in [(admin, first, 1), (admin, second, 0), (allowed, first, 1)]:
        response = client.get(url, headers=headers, params={"office_id": site["id"], "days": 7})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["snapshot_date"] == today.isoformat()
        assert len(data["attendance"]) == 7
        assert data["attendance"][-1]["present"] == expected
        assert len(data["recent_activity"]) == expected
        assert data["site_attendance"][0]["id"] == site["id"]
        assert data["active_employees"] == 1
        if site == second:
            assert data["roster"]["not_checked_in"] == 1
            assert data["roster"]["not_started"] == 1
            assert {row["status"] for row in data["roster_rows"]} == {"not_checked_in", "not_started"}
            assert data["comparison"]["previous"]["absent"] == 1
            assert data["attendance"][-1]["scheduled"] == 2
            assert data["site_attendance"][0]["scheduled_today"] == 2
        else:
            assert data["roster"]["scheduled"] == 0
    assert client.get(url, headers=allowed, params={"office_id": second["id"]}).status_code == 403
    activity = client.get(url, headers=allowed, params={"office_id": first["id"], "activity_page": 1})
    assert activity.status_code == 200, activity.text
    assert activity.json()["activity_pages"] == 1
    assert activity.json()["recent_activity"][0]["event_type"] == "check_in"
    records = "/api/v1/attendance/records"
    live = client.get(records, headers=allowed, params={
        "office_id": first["id"], "date_from": today, "date_to": today, "attendance_status": "confirmed",
    })
    assert live.status_code == 200, live.text
    assert live.json()["total"] == 1
    assert client.get(records, headers=allowed, params={"office_id": second["id"]}).status_code == 403


def test_summary_falls_back_to_effective_shift_but_respects_published_off(client, seed):
    admin = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, admin, org_id)
    worker = _create_employee(client, admin, org_id)
    assigned = client.post(f"/api/v1/employees/{worker['id']}/offices", headers=admin,
                           json={"office_id": office["id"], "is_primary": True})
    assert assigned.status_code == 201, assigned.text
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()

    async def schedule(off=False):
        async with AsyncSession(engine) as db:
            if off:
                db.add(ShiftScheduleWeek(organization_id=org_id, office_id=office["id"],
                                         week_start=today - timedelta(days=today.weekday()), status="published"))
                db.add(EmployeeDailyShift(organization_id=org_id, employee_id=worker["id"], work_date=today))
            else:
                shift = Shift(office_id=office["id"], organization_id=org_id, name="Effective", code="EFF-SUM",
                              start_time=time(8), end_time=time(16))
                db.add(shift)
                await db.flush()
                db.add(EmployeeShiftAssignment(office_id=office["id"], organization_id=org_id, employee_id=worker["id"],
                                               shift_id=shift.id, effective_from=today, effective_until=today))
            await db.commit()

    url = "/api/v1/admin/dashboard/summary"
    parameters = {"office_id": office["id"]}
    asyncio.run(schedule())
    effective = client.get(url, headers=admin, params=parameters)
    assert effective.status_code == 200, effective.text
    assert effective.json()["roster"]["scheduled"] == 1
    asyncio.run(schedule(off=True))
    off = client.get(url, headers=admin, params=parameters)
    assert off.status_code == 200, off.text
    assert off.json()["roster"]["scheduled"] == 0


def test_phase6_dashboard_permissions_reports_and_evidence(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    employee = _create_employee(client, headers, org_id)
    # The unfiltered admin dashboard uses a UTC snapshot, independent of the test host.
    workday = datetime.now(timezone.utc).date()
    record_id = _seed_attendance(org_id, employee["id"], office["id"], workday)

    permissions = client.get("/api/v1/auth/permissions", headers=headers)
    assert permissions.status_code == 200, permissions.text
    body = permissions.json()
    assert "super_admin" in body["roles"]
    assert body["permissions"]["organizations.write"] is True
    assert body["permissions"]["audit.read"] is True
    assert body["permissions"]["system_health.read"] is True

    dashboard = client.get("/api/v1/admin/dashboard", headers=headers)
    assert dashboard.status_code == 200, dashboard.text
    dashboard_body = dashboard.json()
    assert dashboard_body["view"] == "super_admin"
    assert dashboard_body["time_contexts"]["snapshot"]["date"] == workday.isoformat()
    assert dashboard_body["time_contexts"]["period"]["date_from"] <= workday.isoformat()
    assert dashboard_body["metric_definitions"]["absent"]
    assert dashboard_body["attendance"]["target_attendance_rate"] == 100
    action_queue = {
        item["key"]: item for item in dashboard_body["action_queue"]
    }
    assert action_queue["open_exceptions"]["context"] == "current"
    assert action_queue["open_exceptions"]["age_hours"] is not None
    assert action_queue["missing_checkouts"]["count"] >= 1
    assert action_queue["open_exceptions"]["severity"] in {"critical", "high"}
    assert dashboard_body["attendance"]["present"] >= 1

    health = client.get("/api/v1/admin/system-health", headers=headers)
    assert health.status_code == 200, health.text
    health_signals = {signal["key"]: signal for signal in health.json()["signals"]}
    assert health_signals["database"]["status"] == "operational"
    assert "checked_at" in health_signals["database"]
    assert health_signals["background_jobs"]["status"] == "unknown"

    users = client.get("/api/v1/admin/users", headers=headers)
    assert users.status_code == 200, users.text
    assert users.json()["total"] >= 1

    roles = client.get("/api/v1/admin/roles", headers=headers)
    assert roles.status_code == 200, roles.text
    assert any(role["name"] == "super_admin" for role in roles.json())

    # Modul yang tidak dipasang tetap harus 404; attendance, roster, dan rekap laporan sudah aktif.
    for path in (
        "/api/v1/attendance/approvals/history",
        f"/api/v1/attendance/records/{record_id}/evidence",
        "/api/v1/admin/schedules",
        "/api/v1/admin/biometrics/overview",
    ):
        assert client.get(path, headers=headers).status_code == 404, path


def test_phase6_dashboard_reports_active_services_in_scope(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    contracted_office = _create_office(client, headers, org_id)
    other_office = _create_office(client, headers, org_id)
    today = datetime.now(timezone.utc).date()

    customer = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=headers,
        json={
            "name": "Dashboard Service Customer",
            "code": "DASH-" + uuid.uuid4().hex[:8].upper(),
            "user_ids": [],
            "contracts": [
                {
                    "office_id": contracted_office["id"],
                    "service_line": service_line,
                    "start_date": today.isoformat(),
                }
                for service_line in ("security", "cleaning")
            ],
        },
    )
    assert customer.status_code == 201, customer.text

    dashboard = client.get(
        "/api/v1/admin/dashboard",
        params={
            "organization_id": str(org_id),
            "office_id": contracted_office["id"],
            "date_from": today.isoformat(),
            "date_to": today.isoformat(),
        },
        headers=headers,
    )
    assert dashboard.status_code == 200, dashboard.text
    services = {
        item["service_line"]: item
        for item in dashboard.json()["client_service_overview"]
    }
    assert set(services) == {"security", "cleaning"}
    for service in services.values():
        assert service["active_clients"] == 1
        assert service["active_contracts"] == 1
        assert service["active_offices"] == 1
        assert service["roster_assignments"] == 0

    outside_scope = client.get(
        "/api/v1/admin/dashboard",
        params={
            "organization_id": str(org_id),
            "office_id": other_office["id"],
            "date_from": today.isoformat(),
            "date_to": today.isoformat(),
        },
        headers=headers,
    )
    assert outside_scope.status_code == 200, outside_scope.text
    assert outside_scope.json()["client_service_overview"] == []


def test_admin_can_replace_user_multi_role_grants(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)

    employee = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=headers,
        json={"employee_number": "MULTI-USER", "full_name": "Multi Role User",
              "service_line": "cleaning", "office_ids": [office["id"]]},
    ).json()

    created = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "employee_id": employee["id"],
            "email": "multi-role@example.com",
            "full_name": "Multi Role User",
            "password": "Strong-Password-123!",
            "organization_id": str(org_id),
            "roles": [{"name": "employee", "organization_id": str(org_id)}],
            "is_active": True,
        },
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]

    placement_filters = {"search": "MULTI-USER", "service_line": "cleaning", "work_office_id": office["id"]}
    listed = client.get("/api/v1/admin/users", headers=headers, params=placement_filters)
    assert listed.status_code == 200, listed.text
    assert [row["id"] for row in listed.json()["items"]] == [user_id]
    assert client.get("/api/v1/admin/users", headers=headers, params={
        **placement_filters, "office_id": office["id"],
    }).json()["total"] == 0
    other_office = _create_office(client, headers, seed["other"].id)
    hr = secondary_headers(client, seed, email="worksite-hr@example.com", roles=["hr_admin"])
    forbidden = client.get("/api/v1/admin/users", headers=hr, params={"work_office_id": other_office["id"]})
    assert forbidden.status_code == 403, forbidden.text

    grants_path = f"/api/v1/admin/users/{user_id}/roles"
    rejected_scope = client.patch(grants_path, headers=headers, json={"roles": [{"name": "squad_leader"}]})
    assert rejected_scope.status_code == 422, rejected_scope.text
    stale = client.patch(grants_path, headers=headers, json={"roles": [{"name": "employee"}], "expected_grant_ids": []})
    assert stale.status_code == 409, stale.text

    updated = client.patch(
        f"/api/v1/admin/users/{user_id}/roles",
        headers=headers,
        json={
            "reason": "Cakupan tim uji",
            "roles": [
                {"name": "employee", "organization_id": str(org_id)},
                {
                    "name": "supervisor",
                    "organization_id": str(org_id),
                    "office_id": office["id"],
                },
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    roles = {role["name"]: role for role in updated.json()["roles"]}
    assert set(roles) == {"employee", "supervisor"}
    assert roles["supervisor"]["office_id"] == office["id"]

    history = client.get(f"/api/v1/admin/users/{user_id}/role-history", headers=headers)
    assert history.status_code == 200, history.text
    change = history.json()["items"][0]
    assert change["reason"] == "Cakupan tim uji"
    assert change["before"][0]["name"] == "employee"
    assert any(grant["office_name"] == office["name"] for grant in change["after"])

    path = "/api/v1/admin/users"
    criteria = {"search": "MULTI-USER", "organization_id": str(org_id), "office_id": office["id"],
                "access_scope": "single_site", "last_login": "unrecorded", "device_bound": False}
    listing = client.get(path, headers=headers, params=criteria)
    assert listing.status_code == 200, listing.text
    assert [row["id"] for row in listing.json()["items"]] == [user_id]
    assert listing.json()["items"][0]["last_login_at"] is None
    assert client.get(path, headers=headers, params={**criteria, "device_bound": True}).json()["total"] == 0
    assert client.get(path, headers=headers, params={**criteria, "access_scope": "multiple_sites"}).json()["total"] == 0
    profile = client.patch(f"/api/v1/employees/{employee['id']}", headers=headers, json={"service_line": "cleaning"})
    assert profile.status_code == 200, profile.text
    assert client.get(path, headers=headers, params={**criteria, "service_line": "security"}).json()["total"] == 0
    assert client.get(path, headers=headers, params={**criteria, "service_line": "cleaning"}).json()["total"] == 1

    login = client.post("/api/v1/auth/login", json={"email": "multi-role@example.com", "password": "Strong-Password-123!"})
    assert login.status_code == 200, login.text
    assert client.get(path, headers=headers, params=criteria).json()["total"] == 0
    latest = client.get(path, headers=headers, params={"search": "MULTI-USER"}).json()["items"][0]["last_login_at"]
    assert latest
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": login.json()["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text
    assert client.get(path, headers=headers, params={"search": "MULTI-USER"}).json()["items"][0]["last_login_at"] == latest

    async def simulate_inactive_account():
        from app.models.entities import User, UserDevice
        async with AsyncSession(engine) as db:
            user = await db.get(User, uuid.UUID(user_id))
            user.last_login_at = datetime.now(timezone.utc) - timedelta(days=65)
            db.add(UserDevice(user_id=user.id, organization_id=org_id, device_id_hash="test-only-hash"))
            await db.commit()

    asyncio.run(simulate_inactive_account())
    assert client.get(path, headers=headers, params={"search": "MULTI-USER", "device_bound": True, "last_login": "60"}).json()["total"] == 1
    assert client.get(path, headers=headers, params={"search": "MULTI-USER", "device_bound": True, "last_login": "90"}).json()["total"] == 0

    rejected = client.patch(
        f"/api/v1/admin/users/{user_id}/roles",
        headers=headers,
        json={"roles": []},
    )
    assert rejected.status_code == 422


def test_governance_report_is_aggregate_and_super_admin_only(client, seed):
    headers = auth_headers(client)
    employee = _create_employee(client, headers, seed["org"].id)
    now = datetime.now(timezone.utc)

    async def insert_expired_evidence():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(AttendanceEvidenceArtifact(
                organization_id=seed["org"].id,
                employee_id=employee["id"],
                artifact_type="clock_in_selfie",
                storage_backend="local",
                storage_key="private/evidence-path.jpg",
                content_type="image/jpeg",
                byte_size=2048,
                captured_at=now - timedelta(days=10),
                server_received_at=now - timedelta(days=10),
                retention_expires_at=now - timedelta(days=1),
            ))
            await db.commit()

    asyncio.run(insert_expired_evidence())

    response = client.get(
        "/api/v1/reports/governance",
        params={"organization_id": str(seed["org"].id)},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["attendance_evidence"]["expired_pending_prune"] == 1
    assert body["attendance_evidence"]["total_bytes"] == 2048
    assert body["organization_id"] == str(seed["org"].id)
    access = body["access"]
    assert access["total_accounts"] == access["active_accounts"] + access["inactive_accounts"]
    assert isinstance(access["role_grants_by_role"], dict)
    assert "private/evidence-path.jpg" not in str(body)

    other_scope = client.get(
        "/api/v1/reports/governance",
        params={"organization_id": str(seed["other"].id)},
        headers=headers,
    )
    assert other_scope.status_code == 200, other_scope.text
    assert other_scope.json()["attendance_evidence"]["total_artifacts"] == 0

    hr_headers = secondary_headers(
        client, seed, email="governance.hr@example.com", roles=["hr_admin"]
    )
    forbidden = client.get("/api/v1/reports/governance", headers=hr_headers)
    assert forbidden.status_code == 403


def test_phase6_permissions_are_scope_derived(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    employee = _create_employee(client, headers, org_id)
    account_email = f"scope-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        f"/api/v1/employees/{employee['id']}/account",
        headers=headers,
        json={
            "email": account_email,
            "password": "Test-Only-Password-123!",
            "roles": [{"name": "employee", "organization_id": str(org_id)}],
        },
    )
    assert response.status_code == 200, response.text
    employee_headers = auth_headers(client, account_email)
    permissions = client.get("/api/v1/auth/permissions", headers=employee_headers)
    assert permissions.status_code == 200, permissions.text
    body = permissions.json()
    assert body["roles"] == ["employee"]
    assert body["biometric_enabled"] is False
    assert body["permissions"]["organizations.write"] is False
    assert body["permissions"]["reports.read"] is False
    assert body["permissions"]["audit.read"] is False
