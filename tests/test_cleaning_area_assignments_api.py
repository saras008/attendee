import asyncio
import base64
import io
from datetime import datetime, time, timedelta, timezone
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, AuditLog, CleaningActivity
from tests.conftest import ADMIN_PASSWORD, auth_headers, engine, secondary_headers


def _office(client, seed):
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        json={"name": "Cleaning HQ", "code": "CLN-HQ", "latitude": -6.2, "longitude": 106.8},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _employee(client, seed, office_id, number, name):
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        json={
            "employee_number": number,
            "full_name": name,
            "service_line": "cleaning",
            "office_ids": [office_id],
            "primary_office_id": office_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_cleaning_staff_can_report_placement_issue_without_area(client, seed):
    admin = auth_headers(client)
    office = _office(client, seed)
    other_office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=admin,
        json={"name": "Other office", "code": "OTHER-CLN", "latitude": -6.2, "longitude": 106.8},
    )
    assert other_office.status_code == 201, other_office.text

    def account(site, number, role):
        employee_id = _employee(client, seed, site, number, number)
        email = f"{number.lower()}@example.com"
        response = client.post(f"/api/v1/employees/{employee_id}/account", headers=admin, json={
            "email": email, "password": ADMIN_PASSWORD, "roles": [{"name": role}],
        })
        assert response.status_code == 200, response.text
        return auth_headers(client, email)

    staff = account(office, "LOCATION-STAFF", "employee")
    supervisor = account(office, "LOCATION-SUPERVISOR", "supervisor")
    outsider = account(other_office.json()["id"], "OTHER-SUPERVISOR", "supervisor")
    duty = datetime.now(timezone.utc).date()
    dashboard_url = f"/api/v1/cleaning/dashboard?duty_date={duty}"
    assert client.get(dashboard_url, headers=staff).json()["has_scheduled_roster"] is False
    staff_id = client.get("/api/v1/auth/permissions", headers=staff).json()["employee_id"]
    post = client.post("/api/v1/roster/posts", headers=admin, json={
        "office_id": office, "name": "Placement shift", "code": "LOC-CLN", "service_line": "cleaning",
    })
    assert post.status_code == 201, post.text
    roster = client.post("/api/v1/roster/assignments", headers=admin, json={
        "office_id": office, "post_id": post.json()["id"], "employee_id": staff_id,
        "service_line": "cleaning", "duty_date": duty.isoformat(),
        "planned_start": datetime.combine(duty, time(7), tzinfo=timezone.utc).isoformat(),
        "planned_end": datetime.combine(duty, time(15), tzinfo=timezone.utc).isoformat(),
    })
    assert roster.status_code == 201, roster.text
    scheduled = client.get(dashboard_url, headers=staff).json()
    assert scheduled["has_scheduled_roster"] is True
    assert scheduled["assignments"] == []
    url = "/api/v1/cleaning/location-issues"
    report_id = str(uuid4())
    payload = {"report_id": report_id, "description": " Lantai lobi licin. ", "priority": "high"}
    assert client.post(url, headers=staff, json={**payload, "description": " "}).status_code == 422
    for _ in range(2):
        result = client.post(url, headers=staff, json=payload)
        assert result.status_code == 201, result.text
        assert result.json()["id"] == report_id
    assert client.post(url, headers=staff, json={**payload, "description": "Different"}).status_code == 409

    notifications = "/api/v1/guard/notifications"
    visible = client.get(notifications, headers=supervisor).json()["items"]
    assert [(row["id"], row["office_id"], row["body"]) for row in visible] == [
        (report_id, office, "Lantai lobi licin."),
    ]
    for actor in (staff, outsider):
        assert client.get(notifications, headers=actor).json()["items"] == []
        assert client.post(f"{notifications}/{report_id}/ack", headers=actor).status_code == 403
    acknowledged = client.post(f"{notifications}/{report_id}/ack", headers=supervisor)
    assert acknowledged.status_code == 200, acknowledged.text


def test_area_assignment_response_includes_worker_and_supervisor_names(client, seed, monkeypatch):
    headers = auth_headers(client)
    office_id = _office(client, seed)
    worker = _employee(client, seed, office_id, "CLN-W1", "Budi Cleaning")
    supervisor = _employee(client, seed, office_id, "CLN-S1", "Iyus Supervisor")

    post = client.post(
        "/api/v1/roster/posts",
        headers=headers,
        json={"office_id": office_id, "name": "Cleaning Post", "code": "CLN-API", "service_line": "cleaning"},
    ).json()
    duty = datetime.now(timezone.utc).date()
    roster = client.post(
        "/api/v1/roster/assignments",
        headers=headers,
        json={
            "office_id": office_id,
            "post_id": post["id"],
            "employee_id": worker,
            "service_line": "cleaning",
            "duty_date": duty.isoformat(),
            "planned_start": datetime.combine(duty, time(7, 0), tzinfo=timezone.utc).isoformat(),
            "planned_end": datetime.combine(duty, time(15, 0), tzinfo=timezone.utc).isoformat(),
        },
    )
    assert roster.status_code == 201, roster.text

    area = client.post(
        "/api/v1/cleaning/areas",
        headers=headers,
        json={"office_id": office_id, "code": "LOBBY", "name": "Lobby",
              "checklist_items": [{"code": "FLOOR", "label": "Clean floor"}]},
    )
    assert area.status_code == 201, area.text

    created = client.post(
        "/api/v1/cleaning/area-assignments",
        headers=headers,
        json={
            "cleaning_area_id": area.json()["id"],
            "roster_assignment_id": roster.json()["id"],
            "planned_start": datetime.combine(duty, time(8, 0), tzinfo=timezone.utc).isoformat(),
            "planned_end": datetime.combine(duty, time(12, 0), tzinfo=timezone.utc).isoformat(),
            "supervisor_employee_id": supervisor,
        },
    )
    assert created.status_code == 201, created.text
    blocked = client.patch(f"/api/v1/cleaning/areas/{area.json()['id']}", headers=headers, json={
        **area.json(), "expected_checklist_version": 1, "status": "inactive",
    })
    assert blocked.status_code == 409 and "pekerjaan aktif" in blocked.text
    assert created.json()["employee_name"] == "Budi Cleaning"
    assert created.json()["employee_number"] == "CLN-W1"
    assert created.json()["supervisor_name"] == "Iyus Supervisor"

    listed = client.get("/api/v1/cleaning/area-assignments", headers=headers)
    assert listed.status_code == 200, listed.text
    item = next(row for row in listed.json() if row["id"] == created.json()["id"])
    assert item["employee_name"] == "Budi Cleaning"

    def dashboard_headers(employee_id, email, role):
        account = client.post(
            f"/api/v1/employees/{employee_id}/account", headers=headers,
            json={"email": email, "password": ADMIN_PASSWORD, "roles": [{"name": role}]},
        )
        assert account.status_code == 200, account.text
        return auth_headers(client, email)

    supervisor_headers = dashboard_headers(supervisor, "cleaning-supervisor@example.com", "supervisor")
    worker_headers = dashboard_headers(worker, "cleaning-worker@example.com", "employee")
    other_supervisor = _employee(client, seed, office_id, "CLN-S2", "Other Supervisor")
    other_headers = dashboard_headers(other_supervisor, "other-supervisor@example.com", "supervisor")
    dashboard_url = f"/api/v1/cleaning/dashboard?duty_date={duty}"
    assert client.get(dashboard_url, headers=supervisor_headers).json()["assignments"] == []
    team = client.get(f"{dashboard_url}&team=true", headers=supervisor_headers)
    assert team.status_code == 200, team.text
    assert [row["id"] for row in team.json()["assignments"]] == [created.json()["id"]]
    assert [(row["employee_name"], row["status"]) for row in team.json()["team_members"]] == [
        ("Budi Cleaning", "assigned"),
    ]
    assert client.get(f"{dashboard_url}&team=true", headers=other_headers).json()["assignments"] == []
    assert client.get(f"{dashboard_url}&team=true", headers=worker_headers).status_code == 403
    assert client.get(dashboard_url, headers=worker_headers).json()["assigned_area_count"] == 1

    tomorrow = duty + timedelta(days=1)
    active_url = f"/api/v1/cleaning/dashboard?duty_date={tomorrow}&prefer_active=true"
    with monkeypatch.context() as patch:
        patch.setattr("app.cleaning.service._now", lambda: datetime.combine(duty, time(8), tzinfo=timezone.utc))
        active = client.get(active_url, headers=worker_headers).json()
        assert active["duty_date"] == str(duty) and active["assigned_area_count"] == 1
        assert client.get(active_url, headers=other_headers).json()["duty_date"] == str(tomorrow)
        patch.setattr("app.cleaning.service._now", lambda: datetime.combine(duty, time(15), tzinfo=timezone.utc))
        assert client.get(active_url, headers=worker_headers).json()["duty_date"] == str(tomorrow)

    unrostered = _employee(client, seed, office_id, "CLN-W2", "Staf tanpa roster")
    assigned_manager = client.patch(f"/api/v1/employees/{unrostered}", headers=headers,
                                    json={"manager_id": supervisor})
    assert assigned_manager.status_code == 200, assigned_manager.text
    check_in = datetime.combine(duty, time(8, 0), tzinfo=timezone.utc)

    async def save_approved_attendance():
        async with AsyncSession(engine) as db:
            db.add(AttendanceRecord(organization_id=seed["org"].id, employee_id=UUID(unrostered),
                                    office_id=UUID(office_id), attendance_type="check_in", status="approved",
                                    occurred_at=check_in, attendance_date=duty, actual_check_in=check_in,
                                    approval_status="approved", attendance_status="present",
                                    idempotency_key=str(uuid4())))
            await db.commit()

    asyncio.run(save_approved_attendance())
    expanded_url = f"{dashboard_url}&team=true&include_unrostered=true"
    expanded = client.get(expanded_url, headers=supervisor_headers)
    assert expanded.status_code == 200, expanded.text
    attendance = next(row for row in expanded.json()["team_members"] if row["employee_id"] == unrostered)
    assert attendance["status"] == "checked_in" and attendance["roster_assignment_id"] is None
    assert datetime.fromisoformat(attendance["check_in"]) == check_in
    assert client.get(expanded_url, headers=other_headers).json()["team_members"] == []
    legacy_members = client.get(f"{dashboard_url}&team=true", headers=supervisor_headers).json()["team_members"]
    assert [row["employee_id"] for row in legacy_members] == [worker]

    assignment_id = created.json()["id"]
    def submit_checklist(key):
        entry = client.post("/api/v1/cleaning/checklists", headers=worker_headers, json={
            "area_assignment_id": assignment_id, "completed_item_codes": ["FLOOR"], "idempotency_key": key,
        })
        assert entry.status_code == 201, entry.text
        return entry.json()["id"]

    status_url = f"{dashboard_url}&team=true"
    first_checklist = submit_checklist("checklist-first")
    assert client.get(status_url, headers=supervisor_headers).json()["assignments"][0]["inspection_status"] == "pending"
    inspection = {
        "area_assignment_id": assignment_id, "checklist_activity_id": first_checklist,
        "score": 50, "decision": "rework", "notes": "Ulangi pel lantai.", "idempotency_key": "decision-first",
    }
    inspection_url = "/api/v1/cleaning/inspections"
    assert client.post(inspection_url, headers=other_headers, json=inspection).status_code == 403
    assert client.post(inspection_url, headers=supervisor_headers, json={**inspection, "notes": ""}).status_code == 422
    assert client.post(inspection_url, headers=supervisor_headers, json=inspection).status_code == 201
    assert client.get(dashboard_url, headers=worker_headers).json()["assignments"][0]["inspection_status"] == "rework"

    second_checklist = submit_checklist("checklist-second")
    assert client.get(status_url, headers=supervisor_headers).json()["assignments"][0]["inspection_status"] == "pending"
    assert client.post(inspection_url, headers=supervisor_headers, json={
        **inspection, "decision": "accepted", "idempotency_key": "decision-stale",
    }).status_code == 409
    assert client.post(inspection_url, headers=supervisor_headers, json={
        **inspection, "checklist_activity_id": second_checklist, "decision": "accepted",
        "idempotency_key": "decision-second",
    }).status_code == 201
    assert client.get(status_url, headers=supervisor_headers).json()["assignments"][0]["inspection_status"] == "accepted"

    issue = client.post("/api/v1/cleaning/issues", headers=worker_headers, json={
        "area_assignment_id": assignment_id, "idempotency_key": "issue-first",
        "title": "Lantai bocor", "description": "Dekat pintu masuk",
    })
    assert issue.status_code == 201, issue.text
    issue_url = f"/api/v1/cleaning/issues/{issue.json()['id']}"
    assert client.patch(issue_url, headers=other_headers, json={"status": "acknowledged"}).status_code == 403
    ack = client.patch(issue_url, headers=supervisor_headers, json={"status": "acknowledged"})
    assert ack.status_code == 200, ack.text
    assert ack.json()["handled_by_name"] == "Iyus Supervisor"
    resolved = client.patch(issue_url, headers=supervisor_headers, json={
        "status": "resolved", "resolution_note": "Kebocoran ditangani.",
    })
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["handled_by_name"] == "Iyus Supervisor"
    assert client.get(status_url, headers=supervisor_headers).json()["open_issue_count"] == 0
    archived = client.patch(f"/api/v1/cleaning/areas/{area.json()['id']}", headers=headers, json={
        **area.json(), "expected_checklist_version": 1, "status": "inactive",
    })
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "inactive"


def test_checklist_and_issue_photos_are_stored_with_metadata(client, seed, tmp_path, monkeypatch):
    from sqlalchemy import update
    from app.core.config import get_settings
    from app.jobs.prune_operational_photos import prune_operational_photos

    settings = get_settings()
    monkeypatch.setattr(settings, "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "cleaning_photo_retention_days", 7)
    monkeypatch.setattr(settings, "issue_photo_retention_days", 30)
    headers = auth_headers(client)
    office_id = _office(client, seed)
    worker = _employee(client, seed, office_id, "CLN-PHOTO", "Photo Worker")
    post = client.post(
        "/api/v1/roster/posts", headers=headers,
        json={"office_id": office_id, "name": "Photo Post", "code": "CLN-PHOTO", "service_line": "cleaning"},
    ).json()
    duty = datetime.now(timezone.utc).date()
    roster = client.post(
        "/api/v1/roster/assignments", headers=headers,
        json={
            "office_id": office_id, "post_id": post["id"], "employee_id": worker,
            "service_line": "cleaning", "duty_date": duty.isoformat(),
            "planned_start": datetime.combine(duty, time(7, 0), tzinfo=timezone.utc).isoformat(),
            "planned_end": datetime.combine(duty, time(15, 0), tzinfo=timezone.utc).isoformat(),
        },
    ).json()
    area = client.post(
        "/api/v1/cleaning/areas", headers=headers,
        json={
            "office_id": office_id, "code": "PHOTO-AREA", "name": "Photo Area",
            "checklist_items": [{"code": "FLOOR", "label": "Clean floor"}],
        },
    ).json()
    assignment = client.post(
        "/api/v1/cleaning/area-assignments", headers=headers,
        json={
            "cleaning_area_id": area["id"], "roster_assignment_id": roster["id"],
            "planned_start": datetime.combine(duty, time(8, 0), tzinfo=timezone.utc).isoformat(),
            "planned_end": datetime.combine(duty, time(12, 0), tzinfo=timezone.utc).isoformat(),
        },
    ).json()

    buffer = io.BytesIO()
    Image.new("RGB", (80, 80), color="green").save(buffer, format="JPEG")
    photo_b64 = base64.b64encode(buffer.getvalue()).decode()

    checklist = client.post(
        "/api/v1/cleaning/checklists", headers=headers,
        json={
            "area_assignment_id": assignment["id"],
            "completed_item_codes": ["FLOOR"],
            "photo_base64": photo_b64,
            "photo_phase": "before",
            "idempotency_key": "photo-checklist-1",
        },
    )
    assert checklist.status_code == 201, checklist.text
    assert checklist.json()["photo_url"] is None
    assert checklist.json()["has_photo"] is True
    photo = client.get(f"/api/v1/cleaning/activities/{checklist.json()['id']}/photo", headers=headers)
    assert photo.status_code == 200, photo.text
    assert photo.content == buffer.getvalue()
    assert photo.headers["cache-control"] == "private, no-store"

    issue = client.post(
        "/api/v1/cleaning/issues", headers=headers,
        json={
            "area_assignment_id": assignment["id"],
            "title": "Kebocuhan",
            "description": "Air bocor",
            "photo_base64": photo_b64,
            "idempotency_key": "photo-issue-1",
        },
    )
    assert issue.status_code == 201, issue.text

    async def load():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            return list((await db.scalars(
                select(CleaningActivity).where(
                    CleaningActivity.area_assignment_id == assignment["id"]
                )
            )).all())

    activities = asyncio.run(load())
    assert len(activities) == 2
    for activity in activities:
        photo = activity.payload["photo"]
        assert photo["backend"] == "local"
        category = "issue" if activity.activity_type == "issue" else "cleaning"
        assert photo["storage_key"].startswith(f"v2/{category}/{seed['org'].id}/")
        assert photo["sha256"]
        assert photo["byte_size"] == len(buffer.getvalue())

    foreign = secondary_headers(client, seed, email="other-photo-reviewer@example.com",
                                roles=["hr_admin"], organization_id=seed["other"].id)
    photo_url = f"/api/v1/cleaning/activities/{checklist.json()['id']}/photo"
    assert client.get(photo_url, headers=foreign).status_code == 404

    now = datetime.now(timezone.utc)
    async def simulate_retention():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await db.execute(update(CleaningActivity).where(
                CleaningActivity.area_assignment_id == assignment["id"]
            ).values(created_at=now - timedelta(days=10)))
            expired_path = tmp_path / checklist.json()["payload"]["photo"]["storage_key"]
            preview = await prune_operational_photos(db, now=now, dry_run=True)
            assert preview["categories"]["cleaning"]["would_delete"] == 1
            assert preview["categories"]["issue"]["would_delete"] == 0
            assert expired_path.exists()
            result = await prune_operational_photos(db, now=now)
            assert result["categories"]["cleaning"]["deleted"] == 1
            assert not expired_path.exists()
            await db.commit()
            actions = await db.scalars(select(AuditLog.action).where(
                AuditLog.resource_id == UUID(checklist.json()["id"])
            ))
            assert {"cleaning.photo_accessed", "media.photo_expired"} <= set(actions)

    asyncio.run(simulate_retention())
    assert client.get(photo_url, headers=headers).status_code == 404
    assert client.get(f"/api/v1/cleaning/activities/{issue.json()['id']}/photo", headers=headers).status_code == 200
    activities = client.get(f"/api/v1/cleaning/area-assignments/{assignment['id']}/activities", headers=headers).json()
    expired = next(item for item in activities if item["id"] == checklist.json()["id"])
    assert expired["photo_expired"] is True and expired["has_photo"] is False


def test_published_shift_drives_area_assignment_and_checklist_progress(client, seed):
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    admin = auth_headers(client)
    office_id = _office(client, seed)
    supervisor = _employee(client, seed, office_id, "BOARD-SPV", "Supervisor board")
    worker = _employee(client, seed, office_id, "BOARD-WORKER", "Petugas board")
    other = _employee(client, seed, office_id, "BOARD-OTHER", "Petugas di luar tim")
    organization_id = str(seed["org"].id)

    def account(employee_id, email, role):
        created = client.post(f"/api/v1/employees/{employee_id}/account", headers=admin, json={
            "email": email, "password": ADMIN_PASSWORD,
            "roles": [{"name": role, "organization_id": organization_id}],
        })
        assert created.status_code == 200, created.text
        return auth_headers(client, email)

    lead = account(supervisor, "shift-board-supervisor@example.com", "supervisor")
    staff = account(worker, "shift-board-worker@example.com", "employee")
    updated = client.patch(f"/api/v1/employees/{worker}", headers=admin, json={"manager_id": supervisor})
    assert updated.status_code == 200, updated.text

    async def create_shift():
        from app.models.entities import Shift

        async with AsyncSession(engine, expire_on_commit=False) as db:
            shift = Shift(office_id=office_id, organization_id=seed["org"].id, name="Malam", code="M", start_time=time(22),
                          end_time=time(6), crosses_midnight=True)
            db.add(shift)
            await db.commit()
            return str(shift.id)

    shift_id = asyncio.run(create_shift())

    def area(code):
        result = client.post("/api/v1/cleaning/areas", headers=admin, json={
            "office_id": office_id, "code": code, "name": code,
            "instruction": "Cek lantai sebelum menutup area",
            "checklist_items": [{"code": "FLOOR", "label": "Lantai bersih", "required": True}],
        })
        assert result.status_code == 201, result.text
        return result.json()["id"]

    lobby, corridor = area("LOBBY"), area("KORIDOR")
    tz = ZoneInfo("Asia/Jakarta")
    day = datetime.now(tz).date()
    query = {"office_id": office_id, "duty_date": day.isoformat()}
    week = {"office_id": office_id, "week_start": (day - timedelta(days=day.weekday())).isoformat()}
    for employee_id in (worker, other):
        response = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
            "office_id": office_id, "employee_id": employee_id, "work_date": day.isoformat(), "shift_id": shift_id,
        })
        assert response.status_code == 200, response.text
    board_url = "/api/v1/cleaning/shift-board"
    payload = {"cleaning_area_id": lobby, "employee_id": worker, "shift_id": shift_id, "duty_date": day.isoformat()}
    assert client.get(board_url, params=query, headers=staff).status_code == 403
    assert client.post(f"{board_url}/assignments", headers=lead, json=payload).status_code == 409
    published = client.post("/api/v1/shift-matrix/publish", headers=admin, json=week)
    assert published.status_code == 200, published.text
    initial = client.get(board_url, params=query, headers=lead)
    assert initial.status_code == 200, initial.text
    assert [member["id"] for member in initial.json()["workers"]] == [worker]
    assert initial.json()["assignments"] == []
    assert client.post(f"{board_url}/assignments", headers=lead, json={
        **payload, "employee_id": other,
    }).status_code == 404
    assert client.post(f"{board_url}/assignments", headers=lead, json={
        **payload, "planned_start": datetime.combine(day, time(21), tz).isoformat(),
        "planned_end": datetime.combine(day, time(23), tz).isoformat(),
    }).status_code == 422
    response = client.post(f"{board_url}/assignments", headers=lead, json=payload)
    assert response.status_code == 201, response.text
    assignment = response.json()
    retried = client.post(f"{board_url}/assignments", headers=lead, json=payload)
    assert retried.status_code == 201 and retried.json()["id"] == assignment["id"], retried.text
    second = client.post(f"{board_url}/assignments", headers=lead, json={**payload, "cleaning_area_id": corridor})
    assert second.status_code == 201, second.text
    assert second.json()["roster_assignment_id"] == assignment["roster_assignment_id"]

    mobile = client.get("/api/v1/cleaning/dashboard", headers=staff, params={"duty_date": day.isoformat()})
    assert mobile.status_code == 200, mobile.text
    task = next(row for row in mobile.json()["assignments"] if row["id"] == assignment["id"])
    assert task["instruction"] == "Cek lantai sebelum menutup area"
    assert task["checklist_items"][0]["required"]
    assert datetime.fromisoformat(task["area_planned_end"]).astimezone(tz).date() == day + timedelta(days=1)
    completed = client.post("/api/v1/cleaning/checklists", headers=staff, json={
        "area_assignment_id": assignment["id"], "completed_item_codes": ["FLOOR"], "idempotency_key": str(uuid4()),
    })
    assert completed.status_code == 201, completed.text
    report = client.get("/api/v1/reports/operations", params={"office_id": office_id}, headers=admin)
    assert report.status_code == 200, report.text
    cleaning = next(row for row in report.json()["services"] if row["line"] == "cleaning")
    assert (cleaning["areas"], cleaning["checklist"], cleaning["rework"]) == (2, 1, 0)
    progress = client.get(board_url, params=query, headers=lead).json()["assignments"]
    assert {row["area_id"]: row["work_status"] for row in progress} == {
        lobby: "completed", corridor: "not_started",
    }

    updated_area = client.patch(f"/api/v1/cleaning/areas/{lobby}", headers=admin, json={
        "office_id": office_id, "code": "LOBBY", "name": "Lobby",
        "checklist_items": [{"code": "WINDOW", "label": "Kaca bersih", "required": True}],
        "expected_checklist_version": 1,
    })
    assert updated_area.status_code == 200, updated_area.text
    assert updated_area.json()["checklist_version"] == 2
    old_task = next(item for item in client.get(
        "/api/v1/cleaning/dashboard", headers=staff, params={"duty_date": day.isoformat()},
    ).json()["assignments"] if item["id"] == assignment["id"])
    assert old_task["checklist_version"] == 1
    assert old_task["checklist_items"][0]["code"] == "FLOOR"
    assert old_task["checklist_complete"]

    added_report = client.patch(f"/api/v1/employees/{other}", headers=admin, json={"manager_id": supervisor})
    assert added_report.status_code == 200, added_report.text
    replacement_headers = account(other, "shift-board-replacement@example.com", "employee")
    changed = client.patch(f"{board_url}/assignments/{assignment['id']}", headers=lead, json={
        "expected_sequence": assignment["sequence"], "expected_roster_assignment_id": assignment["roster_assignment_id"],
        "sequence": 2, "employee_id": other, "shift_id": shift_id, "reason": "Pergantian petugas",
    })
    assert changed.status_code == 200, changed.text
    assert changed.json()["replaces_assignment_id"] == assignment["id"]
    assert changed.json()["checklist_version"] == 1
    assert changed.json()["sequence"] == 2
    replacement = client.get("/api/v1/cleaning/dashboard", headers=replacement_headers,
                             params={"duty_date": day.isoformat()}).json()["assignments"][0]
    assert replacement["completed_item_codes"] == []
    original = client.get("/api/v1/cleaning/dashboard", headers=staff, params={"duty_date": day.isoformat()}).json()
    assert [item["id"] for item in original["assignments"]] == [second.json()["id"]]
    history = client.get(f"/api/v1/cleaning/area-assignments/{assignment['id']}/activities", headers=staff)
    assert history.status_code == 200 and history.json()[0]["id"] == completed.json()["id"], history.text
    denied = client.post("/api/v1/cleaning/checklists", headers=staff, json={
        "area_assignment_id": assignment["id"], "completed_item_codes": ["FLOOR"], "idempotency_key": str(uuid4()),
    })
    assert denied.status_code == 409, denied.text

    target = day + timedelta(days=1)
    for employee_id in (worker, other):
        result = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
            "office_id": office_id, "employee_id": employee_id, "work_date": target.isoformat(), "shift_id": shift_id,
        })
        assert result.status_code == 200, result.text
    next_week = {**week, "week_start": (target - timedelta(days=target.weekday())).isoformat()}
    next_week["expected_updated_at"] = result.json()["updated_at"]
    published = client.post("/api/v1/shift-matrix/publish", headers=admin, json=next_week)
    assert published.status_code == 200, published.text
    manual = client.post(f"{board_url}/assignments", headers=lead, json={
        **payload, "cleaning_area_id": corridor, "duty_date": target.isoformat(),
    })
    assert manual.status_code == 201, manual.text
    copy_body = {"office_id": office_id, "source_date": day.isoformat(),
                 "target_date": target.isoformat(), "shift_id": shift_id}
    preview = client.post(f"{board_url}/copy", headers=lead, json=copy_body)
    assert preview.status_code == 200, preview.text
    assert preview.json()["count"] == 1 and preview.json()["skipped"] == 1
    copied = client.post(f"{board_url}/copy", headers=lead, json={
        **copy_body, "preview": False, "expected_plan": preview.json()["plan"],
    })
    assert copied.status_code == 200 and copied.json()["count"] == 1, copied.text
    next_board = client.get(board_url, headers=lead, params={**query, "duty_date": target.isoformat()}).json()
    assert {item["id"] for item in next_board["assignments"] if item["area_id"] == corridor} == {manual.json()["id"]}
    next_mobile = client.get("/api/v1/cleaning/dashboard", headers=replacement_headers,
                             params={"duty_date": target.isoformat()}).json()["assignments"][0]
    assert next_mobile["checklist_version"] == 2 and next_mobile["checklist_items"][0]["code"] == "WINDOW"
    assert next_mobile["sequence"] == 2

    # HR can require final approval for priority areas. The assignee receives
    # the requested steps with the inspection note and submits a new checklist.
    priority = client.patch(f"/api/v1/cleaning/areas/{lobby}", headers=admin, json={
        "office_id": office_id, "code": "LOBBY", "name": "Lobby", "is_priority": True,
        "checklist_items": [{"code": "WINDOW", "label": "Kaca bersih", "required": True}],
        "expected_checklist_version": 2,
    })
    assert priority.status_code == 200, priority.text
    review_policy = f"/api/v1/cleaning/oversight/{office_id}/policy"
    assert client.put(review_policy, headers=lead, json={"require_hr_for_priority": True}).status_code == 403
    assert client.put(review_policy, headers=admin, json={"require_hr_for_priority": True}).status_code == 200
    task_id = next_mobile["id"]

    def submit_items(codes):
        return client.post("/api/v1/cleaning/checklists", headers=replacement_headers, json={
            "area_assignment_id": task_id, "completed_item_codes": codes, "idempotency_key": str(uuid4()),
        })

    def inspect(checklist_id, actor, decision, **extra):
        return client.post("/api/v1/cleaning/inspections", headers=actor, json={
            "area_assignment_id": task_id, "checklist_activity_id": checklist_id, "decision": decision,
            "score": 90, "notes": "Periksa kaca sisi luar.", "idempotency_key": str(uuid4()), **extra,
        })

    checklist = submit_items(["WINDOW"])
    assert checklist.status_code == 201, checklist.text
    checklist_id = checklist.json()["id"]
    assert inspect(checklist_id, lead, "rework", rework_item_codes=["MISSING"]).status_code == 422
    rework = inspect(checklist_id, lead, "rework", rework_item_codes=["WINDOW"])
    assert rework.status_code == 201, rework.text
    assert submit_items([]).status_code == 422
    phone = client.get("/api/v1/cleaning/dashboard", headers=replacement_headers,
                       params={"duty_date": target.isoformat()}).json()["assignments"][0]
    assert phone["inspection_status"] == "rework"
    assert phone["rework_item_codes"] == ["WINDOW"]
    resubmitted = submit_items(["WINDOW"])
    assert resubmitted.status_code == 201, resubmitted.text
    assert inspect(checklist_id, lead, "accepted").status_code == 409
    checklist_id = resubmitted.json()["id"]
    awaiting = inspect(checklist_id, lead, "accepted")
    assert awaiting.status_code == 201, awaiting.text
    assert awaiting.json()["payload"]["decision"] == "awaiting_hr"
    assert submit_items(["WINDOW"]).status_code == 409
    oversight_url = "/api/v1/cleaning/oversight"
    summary = client.get(oversight_url, headers=admin, params={"duty_date": target.isoformat()})
    assert summary.status_code == 200, summary.text
    all_issues = [item for location in summary.json() for item in location["issues"]]
    assert any(item["kind"] == "awaiting_hr" and item["area_id"] == lobby for item in all_issues)
    assert client.get(oversight_url, headers=lead, params={"duty_date": target.isoformat()}).status_code == 403
    assert inspect(checklist_id, lead, "accepted", hr_approval=True).status_code == 403
    approved = inspect(checklist_id, admin, "accepted", hr_approval=True)
    assert approved.status_code == 201, approved.text
    assert approved.json()["payload"]["approval_for"] == awaiting.json()["id"]
    board_after = client.get(board_url, headers=lead, params={**query, "duty_date": target.isoformat()})
    assert next(item for item in board_after.json()["assignments"] if item["id"] == task_id)["inspection_status"] == "accepted"

    pantry = area("PANTRY")
    assert client.patch(f"/api/v1/cleaning/areas/{pantry}", headers=admin, json={
        "office_id": office_id, "code": "PANTRY", "name": "Pantry",
        "is_priority": True, "expected_checklist_version": 1, "checklist_items": [{"code": "A", "label": "Lantai"}],
    }).status_code == 200
    for index in range(2):
        finding = client.post("/api/v1/cleaning/issues", headers=replacement_headers, json={
            "area_assignment_id": task_id, "title": f"Temuan kaca {index}",
            "description": "Kaca sisi luar perlu diperiksa", "priority": "normal",
            "idempotency_key": str(uuid4()),
        })
        assert finding.status_code == 201, finding.text
    updated_summary = client.get(oversight_url, headers=admin, params={"duty_date": target.isoformat()})
    assert updated_summary.status_code == 200, updated_summary.text
    issues = [item for location in updated_summary.json() for item in location["issues"]]
    assert not any(item["kind"] == "awaiting_hr" and item["area_id"] == lobby for item in issues)
    assert any(item["kind"] == "unassigned" and item["area_id"] == pantry and item["shift_id"] == shift_id
               for item in issues)
    assert any(item["kind"] == "repeated" and item["area_id"] == lobby and item["count"] == 3
               for item in issues)


def test_shared_floor_packages_keep_progress_and_contributors_after_replacement(client, seed):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta

    admin = auth_headers(client)
    office = _office(client, seed)
    org = seed["org"].id
    supervisor = _employee(client, seed, office, "PKG-SPV", "Supervisor paket")
    employees = [_employee(client, seed, office, f"PKG-{i}", f"Petugas paket {i}") for i in range(3)]

    def account(employee_id, index, role="employee"):
        email = f"package-{index}@example.com"
        response = client.post(f"/api/v1/employees/{employee_id}/account", headers=admin, json={
            "email": email, "password": ADMIN_PASSWORD, "roles": [{"name": role, "organization_id": str(org)}],
        })
        assert response.status_code == 200, response.text
        return auth_headers(client, email)

    lead = account(supervisor, "lead", "supervisor")
    staff = [account(employee, i) for i, employee in enumerate(employees)]
    day = datetime.now(timezone.utc).date()
    iso = day.isoformat()

    async def shift_template():
        from app.models.entities import Shift
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = Shift(office_id=office, organization_id=org, name="Pagi", code="PKG-S", start_time=time(7), end_time=time(15))
            db.add(row)
            await db.commit()
            return str(row.id)

    shift = asyncio.run(shift_template())
    for employee in employees:
        changed = client.patch(f"/api/v1/employees/{employee}", headers=admin, json={"manager_id": supervisor})
        assert changed.status_code == 200, changed.text
        cell = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
            "office_id": office, "employee_id": employee, "work_date": iso, "shift_id": shift,
        })
        assert cell.status_code == 200, cell.text
    week = client.post("/api/v1/shift-matrix/publish", headers=admin, json={
        "office_id": office, "week_start": (day - timedelta(days=day.weekday())).isoformat(),
    })
    assert week.status_code == 200, week.text

    base = "/api/v1/cleaning"

    def area(code, **fields):
        response = client.post(f"{base}/areas", headers=admin, json={
            "office_id": office, "code": code, "name": code, **fields,
        })
        assert response.status_code == 201, response.text
        return response.json()["id"]

    floor = area("LANTAI-3", is_floor=True)
    checklist = [{"code": "A", "label": "Bagian A"}, {"code": "B", "label": "Bagian B"}]
    shared = area("KACA", parent_area_id=floor, workers_required=2, inspection_required=True, checklist_items=checklist)
    singles = [area(code, parent_area_id=floor, checklist_items=checklist[:1]) for code in ("TOILET", "KORIDOR")]
    path = f"{base}/shift-board/assignments"

    def assign(area_id, start, end, employee, coworkers=()):
        return client.post(path, headers=lead, json={
            "cleaning_area_id": area_id, "employee_id": employee, "coworker_ids": list(coworkers),
            "shift_id": shift, "duty_date": iso,
            "planned_start": f"{iso}T{start}:00+07:00", "planned_end": f"{iso}T{end}:00+07:00",
        })

    created = assign(shared, "09:00", "11:00", employees[0], employees[1:2])
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]
    assert assign(singles[0], "10:00", "12:00", employees[1]).status_code == 409
    for i, item in enumerate(singles):
        single = assign(item, "07:00", "08:30", employees[i])
        assert single.status_code == 201, single.text
        response = client.post(f"{base}/checklists", headers=staff[i], json={
            "area_assignment_id": single.json()["id"], "completed_item_codes": ["A"], "idempotency_key": str(uuid4()),
        })
        assert response.status_code == 201, response.text

    def submit(index, codes):
        return client.post(f"{base}/checklists", headers=staff[index], json={
            "area_assignment_id": task_id, "completed_item_codes": codes, "idempotency_key": str(uuid4()),
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(submit, 0, ["A"])
        b = pool.submit(submit, 1, ["B"])
        first, second = a.result(), b.result()
    assert [first.status_code, second.status_code] == [201, 201], (first.text, second.text)

    def tasks(headers):
        response = client.get(f"{base}/dashboard", headers=headers, params={"duty_date": iso})
        assert response.status_code == 200, response.text
        return {task["id"]: task for task in response.json()["assignments"]}

    for headers in staff[:2]:
        item = tasks(headers)[task_id]
        assert sorted(item["completed_item_codes"]) == ["A", "B"]
        assert len(item["members"]) == 2
    assert task_id not in tasks(staff[2])
    switched = client.patch(f"{path}/{task_id}/members", headers=lead, json={
        "lead_employee_id": employees[0], "coworker_ids": employees[2:],
        "expected_employee_ids": employees[:2], "reason": "Pergantian petugas uji",
    })
    assert switched.status_code == 200, switched.text
    assert task_id not in tasks(staff[1])
    assert sorted(tasks(staff[2])[task_id]["completed_item_codes"]) == ["A", "B"]
    assert submit(1, ["A"]).status_code == 403
    board = client.get(f"{base}/shift-board", headers=lead, params={"office_id": office, "duty_date": iso}).json()
    assert board["floors"][0]["completed"] == 2
    assert board["floors"][0]["status"] == "pending"
    history = client.get(f"{base}/area-assignments/{task_id}/activities", headers=staff[2])
    assert history.status_code == 200, history.text
    contributions = [entry for entry in history.json() if entry["activity_type"] == "checklist"]
    assert {entry["actor_name"] for entry in contributions} == {"Petugas paket 0", "Petugas paket 1"}
    assert {code for entry in contributions for code in entry["payload"]["new_item_codes"]} == {"A", "B"}
    sites = client.get(f"{base}/site-options", headers=lead)
    assert sites.status_code == 200, sites.text
    assert office in {row["id"] for row in sites.json()["items"]}
    checklist_id = tasks(staff[2])[task_id]["checklist_activity_id"]
    image = io.BytesIO()
    Image.new("RGB", (80, 80), color="green").save(image, format="JPEG")
    payload = {
        "submitted_by": client.get("/api/v1/auth/me", headers=staff[2]).json()["id"],
        "area_assignment_id": task_id, "photo_phase": "after",
        "photo_base64": base64.b64encode(image.getvalue()).decode(), "idempotency_key": str(uuid4()),
    }
    wrong_owner = client.post(f"{base}/photos", headers=staff[0], json=payload)
    assert wrong_owner.status_code == 403
    original = client.post(f"{base}/photos", headers=staff[2], json=payload)
    assert original.status_code == 201, original.text
    duplicate = client.post(f"{base}/photos", headers=staff[2], json=payload)
    assert duplicate.json()["id"] == original.json()["id"]
    assert "_request_digest" not in duplicate.text
    changed = client.post(f"{base}/photos", headers=staff[2], json={**payload, "photo_base64": "YQ=="})
    assert changed.status_code == 409
    requested = client.post(f"{base}/inspections", headers=lead, json={
        "area_assignment_id": task_id, "checklist_activity_id": checklist_id, "decision": "rework",
        "score": 80, "notes": "Ulangi foto sesudah", "rework_photo_phases": ["after"],
        "idempotency_key": str(uuid4()),
    })
    assert requested.status_code == 201, requested.text
    assert submit(2, ["A", "B"]).status_code == 422
    revision = client.post(f"{base}/photos", headers=staff[2], json={**payload, "idempotency_key": str(uuid4())})
    assert revision.status_code == 201, revision.text
    assert revision.json()["payload"]["rework_for"] == requested.json()["id"]
    assert submit(2, ["A", "B"]).status_code == 201
    mine = client.get(f"{base}/photos/mine", headers=staff[2])
    assert [item["id"] for item in mine.json()] == [revision.json()["id"], original.json()["id"]]
    old_photo = f"{base}/activities/{original.json()['id']}/photo"
    assert client.get(old_photo, headers=staff[2]).content == image.getvalue()
    assert client.get(old_photo, headers=staff[1]).status_code == 403
    checklist_id = tasks(staff[2])[task_id]["checklist_activity_id"]
    accepted = client.post(f"{base}/inspections", headers=lead, json={
        "area_assignment_id": task_id, "checklist_activity_id": checklist_id, "decision": "accepted",
        "score": 100, "idempotency_key": str(uuid4()),
    })
    assert accepted.status_code == 201, accepted.text
    board = client.get(f"{base}/shift-board", headers=lead, params={"office_id": office, "duty_date": iso}).json()
    assert board["floors"][0]["completed"] == 3
    assert board["floors"][0]["status"] == "completed"
    audit = client.get(f"{base}/area-assignments/{task_id}/history", headers=lead)
    assert audit.status_code == 200, audit.text
    records = audit.json()["events"]
    assert any(event["action"] == "inspection" and event["decision"] == "accepted" for event in records)
    assert any(event.get("reason") == "Pergantian petugas uji" and event["before"] and event["after"]
               for event in records)
    assert client.get(f"{base}/area-assignments/{task_id}/history", headers=staff[2]).status_code == 403

    lobby = area("LOBI", checklist_items=checklist)
    solo = assign(lobby, "11:00", "12:00", employees[0])
    assert solo.status_code == 201, solo.text
    solo_id = solo.json()["id"]
    started = client.post(f"{base}/checklists", headers=staff[0], json={
        "area_assignment_id": solo_id, "completed_item_codes": ["A"], "idempotency_key": str(uuid4()),
    })
    assert started.status_code == 201, started.text
    expanded = client.patch(f"{path}/{solo_id}/members", headers=lead, json={
        "lead_employee_id": employees[0], "coworker_ids": [employees[1]],
        "expected_employee_ids": [employees[0]], "reason": "Bantu selesaikan lobi",
    })
    assert expanded.status_code == 200, expanded.text
    assert tasks(staff[1])[solo_id]["completed_item_codes"] == ["A"]


def test_area_template_preview_preserves_local_changes_and_rejects_stale_copy(client, seed):
    admin = auth_headers(client)
    def site(code, organization_id=None):
        response = client.post(f"/api/v1/offices?organization_id={organization_id or seed['org'].id}", headers=admin,
                               json={"name": code, "code": code, "latitude": -6.2, "longitude": 106.8})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    source, target, second = [site(code) for code in ("SRC-TPL", "DST-TPL", "DST-SECOND")]
    base = "/api/v1/cleaning"
    def make(office, code, **extra):
        response = client.post(f"{base}/areas", headers=admin, json={
            "office_id": office, "code": code, "name": code, **extra,
        })
        assert response.status_code == 201, response.text
        return response.json()

    floor = make(source, "F1", is_floor=True)["id"]
    make(source, "GATE", parent_area_id=floor, workers_required=2, inspection_required=True,
         checklist_items=[{"code": "GLASS", "label": "Kaca"}])
    make(target, "GATE", name="Paket lokal", checklist_items=[{"code": "A", "label": "Lantai"}])
    created = client.post(f"{base}/area-templates", headers=admin, json={
        "source_office_id": source, "name": "Kantor", "category": "Gedung",
    })
    assert created.status_code == 201, created.text
    assert created.json()["area_count"] == 2
    path = f"{base}/area-templates/apply"
    payload = {"template_id": created.json()["id"], "target_office_ids": [target, second]}
    preview = client.post(path, headers=admin, json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["added"] == 3
    assert any(row["status"] == "review" for site_ in preview.json()["sites"] for row in site_["rows"])
    assert client.get(f"{base}/areas", headers=admin, params={"office_id": second}).json() == []
    make(second, "F1", is_floor=True)
    stale = client.post(path, headers=admin, json={**payload, "preview_token": preview.json()["preview_token"]})
    assert stale.status_code == 409, stale.text
    preview = client.post(path, headers=admin, json=payload).json()
    applied = client.post(path, headers=admin, json={**payload, "preview_token": preview["preview_token"]})
    assert applied.status_code == 200, applied.text
    assert applied.json()["added"] == 2
    areas = client.get(f"{base}/areas", headers=admin, params={"office_id": second}).json()
    by_code = {area["code"]: area for area in areas}
    assert by_code["GATE"]["parent_area_id"] == by_code["F1"]["id"]
    assert by_code["GATE"]["workers_required"] == 2
    assert by_code["GATE"]["checklist_items"][0]["code"] == "GLASS"
    target_areas = client.get(f"{base}/areas", headers=admin, params={"office_id": target}).json()
    assert any(row["name"] == "Paket lokal" for row in target_areas)
    assert client.post(path, headers=admin, json=payload).json()["added"] == 0
    foreign = site("FOREIGN-TPL", seed["other"].id)
    assert client.post(path, headers=admin, json={**payload, "target_office_ids": [foreign]}).status_code == 403


def test_week_pattern_waits_for_roster_and_preserves_daily_assignments(client, seed):
    from datetime import timedelta

    admin = auth_headers(client)
    office = _office(client, seed)
    org = seed["org"].id
    people = [_employee(client, seed, office, f"PAT-{i}", f"Petugas pola {i}") for i in range(2)]
    day = datetime.now(timezone.utc).date()
    monday = day - timedelta(days=day.weekday())

    async def shift_template():
        from app.models.entities import Shift
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = Shift(office_id=office, organization_id=org, name="Pagi", code="PAT-S", start_time=time(7), end_time=time(15))
            db.add(row)
            await db.commit()
            return str(row.id)

    shift = asyncio.run(shift_template())
    base = "/api/v1/cleaning"
    def package(code, **fields):
        response = client.post(f"{base}/areas", headers=admin, json={
            "office_id": office, "code": code, "name": code, **fields,
        })
        assert response.status_code == 201, response.text
        return response.json()["id"]

    floor = package("PAT-F", is_floor=True)
    shared = package("PAT-P", parent_area_id=floor, workers_required=2, checklist_items=[{"code": "A", "label": "Tugas"}])
    manual = package("PAT-M", parent_area_id=floor, checklist_items=[{"code": "A", "label": "Pel"}])
    for employee in people:
        response = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
            "office_id": office, "employee_id": employee, "work_date": day.isoformat(), "shift_id": shift,
        })
        assert response.status_code == 200, response.text
    params = {"office_id": office}
    payload = {"name": "Pola Gedung", "rules": [
        {"area_id": manual, "shift_id": shift, "weekday": day.weekday(), "duration_minutes": 60},
        {"area_id": shared, "shift_id": shift, "weekday": day.weekday(), "start_offset_minutes": 60, "duration_minutes": 90},
        {"area_id": shared, "shift_id": shift, "weekday": (day.weekday() + 1) % 7},
    ]}
    patterns = f"{base}/week-patterns"
    saved = client.post(patterns, headers=admin, params=params, json=payload)
    assert saved.status_code == 201, saved.text
    identifier = saved.json()["id"]
    path = f"{patterns}/{identifier}/run"
    week = {"week_start": monday.isoformat()}
    pending = client.post(path, headers=admin, json=week)
    assert pending.status_code == 200, pending.text
    assert all(row["status"] == "pending" for row in pending.json()["rows"])
    published = client.post("/api/v1/shift-matrix/publish", headers=admin, json={"office_id": office, **week})
    assert published.status_code == 200, published.text

    existing = client.post(f"{base}/shift-board/assignments", headers=admin, json={
        "cleaning_area_id": manual, "employee_id": people[0], "shift_id": shift, "duty_date": day.isoformat(),
        "planned_start": f"{day}T07:00:00+07:00", "planned_end": f"{day}T08:00:00+07:00",
    })
    assert existing.status_code == 201, existing.text
    stale = client.post(path, headers=admin, json={**week, "preview_token": pending.json()["preview_token"]})
    assert stale.status_code == 409, stale.text
    preview = client.post(path, headers=admin, json=week)
    assert preview.status_code == 200, preview.text
    rows = preview.json()["rows"]
    assert {row["status"] for row in rows} == {"ready", "skip", "pending"}
    assert len(next(row for row in rows if row["status"] == "ready")["workers"]) == 2
    apply = {**week, "preview_token": preview.json()["preview_token"]}
    result = client.post(path, headers=admin, json=apply)
    assert result.status_code == 200, result.text
    created_id = next(row["assignment_id"] for row in result.json()["rows"] if row["status"] == "created")
    assert client.post(path, headers=admin, json=apply).json() == result.json()
    board = client.get(f"{base}/shift-board", headers=admin, params={**params, "duty_date": day.isoformat()}).json()
    assert {row["id"] for row in board["assignments"]} == {existing.json()["id"], created_id}
    assert len(next(row for row in board["assignments"] if row["id"] == created_id)["members"]) == 2
    listed = client.get(patterns, headers=admin, params=params).json()
    assert listed["patterns"][0]["last_run"]["applied"]
    next_week = {"week_start": (monday + timedelta(days=7)).isoformat()}
    next_plan = client.post(path, headers=admin, json=next_week).json()
    next_run = client.post(path, headers=admin, json={**next_week, "preview_token": next_plan["preview_token"]})
    assert next_run.status_code == 200, next_run.text
    # The exception from the earlier week remains visible on its original duty date.
    pending_day = next(row["duty_date"] for row in result.json()["rows"] if row["status"] == "pending")
    earlier_board = client.get(f"{base}/shift-board", headers=admin,
                               params={**params, "duty_date": pending_day}).json()
    assert any(row["area_id"] == shared for row in earlier_board["pending_packages"])
    assert client.post(path, headers=admin, json=apply).json() == result.json()
    outdated = client.patch(f"{patterns}/{identifier}", headers=admin, params=params,
                            json={**payload, "expected_version": 2})
    assert outdated.status_code == 409, outdated.text


def test_cleaning_standard_rollout_guards_contract_checklist_and_reports_site(client, seed, monkeypatch):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    admin = auth_headers(client)
    base = "/api/v1/cleaning"

    def site(code):
        response = client.post(f"/api/v1/offices?organization_id={seed['org'].id}", headers=admin,
                               json={"name": code, "code": code, "latitude": -6.2, "longitude": 106.8})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    source, target, future_site = [site(code) for code in ("STD-SRC", "STD-DST", "STD-FUTURE")]

    def area(office, code, items=None):
        response = client.post(f"{base}/areas", headers=admin, json={
            "office_id": office, "code": code, "name": code, "checklist_items": items or [],
        })
        assert response.status_code == 201, response.text

    area(source, "LOBBY", [{"code": "GLASS", "label": "Kaca"}])
    created = client.post(f"{base}/area-templates", headers=admin, json={
        "source_office_id": source, "name": "Standar kantor",
    })
    assert created.status_code == 201, created.text
    template = created.json()["id"]
    versions_path = f"{base}/area-templates/{template}/versions"
    published = client.post(versions_path, headers=admin, json={
        "source_office_id": source, "expected_version": 1,
        "required_items": [{"area_code": "LOBBY", "item_code": "GLASS"}],
    })
    assert published.status_code == 201, published.text
    assert published.json()["version"] == 2
    assert client.get(versions_path, headers=admin).json()["current_version"] == 2

    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    schedule = f"{base}/standards/schedule"
    args = {"office_ids": [target], "template_id": template, "version": 2, "effective_date": str(today)}

    def preview(payload):
        response = client.post(schedule, headers=admin, json=payload)
        assert response.status_code == 200, response.text
        return response.json()["preview_token"]

    token = preview(args)
    area(target, "LOCAL", [{"code": "A", "label": "Lantai"}])
    stale = client.post(schedule, headers=admin, json={**args, "preview_token": token})
    assert stale.status_code == 409, stale.text
    confirmed = client.post(schedule, headers=admin, json={**args, "preview_token": preview(args)})
    assert confirmed.status_code == 200, confirmed.text

    areas = client.get(f"{base}/areas", headers=admin, params={"office_id": target}).json()
    assert {row["code"] for row in areas} == {"LOCAL", "LOBBY"}
    lobby = next(row for row in areas if row["code"] == "LOBBY")
    assert lobby["checklist_items"][0]["required"] is True
    rejected = client.patch(f"{base}/areas/{lobby['id']}", headers=admin, json={
        "office_id": target, "code": lobby["code"], "name": lobby["name"],
        "expected_checklist_version": lobby["checklist_version"], "checklist_items": [],
    })
    assert rejected.status_code == 422 and "Item wajib kontrak" in rejected.text, rejected.text
    rollouts = client.get(f"{base}/standards/site", headers=admin, params={"office_id": target})
    assert rollouts.status_code == 200, rollouts.text
    assert rollouts.json()[0]["status"] == "active"

    future = {**args, "office_ids": [future_site], "effective_date": str(today + timedelta(days=1))}
    response = client.post(schedule, headers=admin, json={**future, "preview_token": preview(future)})
    assert response.status_code == 200, response.text
    response = client.get(f"{base}/oversight/portfolio", headers=admin, params={
        "office_id": future_site, "duty_date": str(today), "page": 1,
    })
    assert response.status_code == 200, response.text
    assert any(issue["kind"] == "standard_outdated" for issue in response.json()["items"][0]["issues"])
    assert client.get(f"{base}/areas", headers=admin, params={"office_id": future_site}).json() == []

    from app.cleaning import standards

    class NextDay(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(days=1)

    monkeypatch.setattr(standards, "datetime", NextDay)
    response = client.get(f"{base}/standards/site", headers=admin, params={"office_id": future_site})
    assert response.status_code == 200, response.text
    assert response.json()[0]["status"] == "active"


def test_area_names_and_activation(client, seed):
    headers = auth_headers(client)
    path = "/api/v1/cleaning/areas"
    data = {"office_id": _office(client, seed), "code": "WC1", "name": "Toilet",
            "floor_label": "Lantai 1", "checklist_items": [{"code": "A", "label": "Pel"}]}
    assert client.post(path, headers=headers, json={**data, "checklist_items": []}).status_code == 422
    area = client.post(path, headers=headers, json=data).json()
    second = {**data, "code": "WC2", "name": " toilet "}
    assert client.post(path, headers=headers, json=second).status_code == 409
    assert client.post(path, headers=headers, json={**second, "floor_label": "Lantai 2"}).status_code == 201
    url = f"{path}/{area['id']}"
    for version, status in enumerate(("inactive", "active"), start=1):
        response = client.patch(url, headers=headers, json={
            **data, "expected_checklist_version": version, "status": status,
        })
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
        listed = client.get(path, headers=headers).json()
        assert any(row["id"] == area["id"] for row in listed) == (status == "active")
        assert len(client.get(path, headers=headers, params={"include_inactive": True}).json()) == 2
