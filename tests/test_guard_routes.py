import asyncio
import base64
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Shift
from app.models.entities import VisitorLog
from tests.conftest import auth_headers, engine, secondary_headers

DUTY_DATE = date(2026, 6, 3)  # Wednesday: a scheduled working day in the generated week


def test_visitor_access_active_search_idempotency_and_concurrent_checkout(client, seed, employee):
    office_id = employee["office_id"]
    payload = {
        "office_id": office_id, "visitor_name": "Tamu Uji", "purpose": "Rapat",
        "host_name": "PIC Uji", "phone": "0000000", "request_id": str(uuid4()),
    }
    path = "/api/v1/guard/visitors"
    assert client.post(path, json=payload, headers=employee["headers"]).status_code == 403
    _make_security(client, seed, employee["employee_id"])
    guard = employee["headers"]
    supervisor = secondary_headers(
        client, seed, email="visitor-supervisor@example.com", roles=["supervisor"],
    )
    danru = secondary_headers(
        client, seed, email="visitor-danru@example.com", roles=["squad_leader"],
        office_id=office_id,
    )
    auditor = secondary_headers(client, seed, email="visitor-auditor@example.com", roles=["auditor"])
    assert client.post(path, json=payload, headers=supervisor).status_code == 403
    sites = client.get(f"{path}/sites", headers=guard)
    assert sites.status_code == 200, sites.text
    assert [(site["id"], site["can_record"]) for site in sites.json()] == [(office_id, True)]
    first = client.post(path, json=payload, headers=guard)
    assert first.status_code == 201, first.text
    visitor_id = first.json()["id"]
    assert client.post(path, json=payload, headers=guard).json()["id"] == visitor_id
    assert client.post(path, json={**payload, "purpose": "Perubahan"}, headers=guard).status_code == 409

    async def insert_history():
        async with AsyncSession(engine) as db:
            active = await db.get(VisitorLog, UUID(visitor_id))
            active.checked_in_at -= timedelta(days=2)
            now = datetime.now(timezone.utc)
            for index in range(201):
                db.add(VisitorLog(
                    organization_id=seed["org"].id, office_id=UUID(office_id),
                    visitor_name=f"Kunjungan Uji {index}", purpose="Selesai",
                    checked_in_at=now - timedelta(hours=1), checked_out_at=now,
                ))
            await db.commit()

    asyncio.run(insert_history())
    active = client.get(f"{path}/page", params={"office_id": office_id, "search": "PIC Uji"}, headers=guard)
    assert active.status_code == 200, active.text
    assert active.json()["total"] == 1
    assert active.json()["items"][0]["id"] == visitor_id
    observed = client.get(f"{path}/page", params={"office_id": office_id}, headers=auditor)
    assert observed.status_code == 200, observed.text
    assert observed.json()["items"][0]["phone"] is None
    assert client.get(f"{path}/sites", headers=auditor).json()[0]["can_record"] is False
    history = client.get(f"{path}/page", params={
        "office_id": office_id, "status": "history", "page": 2, "page_size": 1,
    }, headers=danru)
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 201
    assert len(history.json()["items"]) == 1

    with ThreadPoolExecutor(max_workers=2) as pool:
        outs = list(pool.map(
            lambda headers: client.post(f"{path}/{visitor_id}/checkout", headers=headers),
            [guard, danru],
        ))
    assert [response.status_code for response in outs] == [200, 200]
    assert outs[0].json()["checked_out_at"] == outs[1].json()["checked_out_at"]
    assert client.get(f"{path}/page", params={"office_id": office_id}, headers=guard).json()["total"] == 0


def _make_security(client, seed, employee_id: str) -> None:
    headers = auth_headers(client)
    position = client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}",
        headers=headers, json={"name": "Security Guard", "code": "SEC-GUARD"},
    )
    assert position.status_code == 201, position.text
    updated = client.patch(
        f"/api/v1/employees/{employee_id}", headers=headers,
        json={"position_id": position.json()["id"]},
    )
    assert updated.status_code == 200, updated.text


def _create_shift(seed, office_id, *, night=False) -> None:
    async def _insert():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(Shift(
                office_id=office_id, organization_id=seed["org"].id, name="Pagi", code="PAGI-GRD",
                start_time=time(22) if night else time(7),
                end_time=time(6) if night else time(15), crosses_midnight=night,
            ))
            await db.commit()

    asyncio.run(_insert())


def _publish_week(client, office_id: str, duty_date: date) -> None:
    headers = auth_headers(client)
    week = {
        "office_id": office_id,
        "week_start": (duty_date - timedelta(days=duty_date.weekday())).isoformat(),
    }
    generated = client.post("/api/v1/shift-matrix/generate", headers=headers, json=week)
    assert generated.status_code == 200, generated.text
    published = client.post("/api/v1/shift-matrix/publish", headers=headers, json=week)
    assert published.status_code == 200, published.text


def _checkpoint(client, headers, office_id: str, code: str) -> str:
    response = client.post(
        "/api/v1/guard/checkpoints",
        headers=headers,
        json={
            "office_id": office_id,
            "name": f"Checkpoint {code}",
            "code": code,
            "qr_token": f"qr-token-{code}-long",
            "latitude": -6.2,
            "longitude": 106.8,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_super_admin_patrol_resources_use_the_selected_office_organization(client, seed):
    headers = auth_headers(client)
    office = client.post(
        f"/api/v1/offices?organization_id={seed['other'].id}",
        headers=headers,
        json={
            "name": "Other Security Site",
            "code": "OTHER-SEC",
            "latitude": -6.3,
            "longitude": 106.9,
            "geofence_radius": 100,
        },
    )
    assert office.status_code == 201, office.text
    office_id = office.json()["id"]

    checkpoint = client.post(
        "/api/v1/guard/checkpoints",
        headers=headers,
        json={
            "office_id": office_id,
            "name": "Other Gate",
            "code": "OTHER-GATE",
            "qr_token": "other-gate-unique-token",
            "latitude": -6.3,
            "longitude": 106.9,
        },
    )
    assert checkpoint.status_code == 201, checkpoint.text
    assert checkpoint.json()["organization_id"] == str(seed["other"].id)

    route = client.post(
        "/api/v1/guard/routes",
        headers=headers,
        json={"office_id": office_id, "code": "OTHER-PATROL", "name": "Other Patrol"},
    )
    assert route.status_code == 201, route.text
    assert route.json()["organization_id"] == str(seed["other"].id)

    routes = client.get("/api/v1/guard/routes", headers=headers, params={"office_id": office_id})
    assert routes.status_code == 200, routes.text
    assert [item["id"] for item in routes.json()] == [route.json()["id"]]


def test_route_checkpoint_order_and_schedule_assignment_are_backend_authoritative(client, seed, employee):
    headers = auth_headers(client)
    office_id = employee["office_id"]
    duty_date = DUTY_DATE
    _make_security(client, seed, employee["employee_id"])
    _create_shift(seed, office_id)
    _publish_week(client, office_id, duty_date)

    first = _checkpoint(client, headers, office_id, "GATE")
    second = _checkpoint(client, headers, office_id, "LOBBY")

    route = client.post(
        "/api/v1/guard/routes",
        headers=headers,
        json={"office_id": office_id, "code": "RUTE-A", "name": "Rute Pagi"},
    )
    assert route.status_code == 201, route.text
    route_id = route.json()["id"]

    ordered = client.put(
        f"/api/v1/guard/routes/{route_id}/checkpoints",
        headers=headers,
        json={
            "items": [
                {"checkpoint_id": second, "position": 0},
                {"checkpoint_id": first, "position": 1},
            ]
        },
    )
    assert ordered.status_code == 200, ordered.text
    assert [row["checkpoint"]["code"] for row in ordered.json()] == ["LOBBY", "GATE"]
    assert [row["position"] for row in ordered.json()] == [0, 1]

    duplicate = client.put(
        f"/api/v1/guard/routes/{route_id}/checkpoints",
        headers=headers,
        json={"items": [
            {"checkpoint_id": first, "position": 0},
            {"checkpoint_id": second, "position": 0},
        ]},
    )
    assert duplicate.status_code == 422, duplicate.text

    assignment = {
        "route_id": route_id,
        "employee_id": employee["employee_id"],
        "duty_date": duty_date.isoformat(),
    }
    supervisor = secondary_headers(
        client, seed, email="supervisor-patrol@example.com", roles=["supervisor"],
    )
    assert client.post(
        "/api/v1/guard/route-assignments", headers=supervisor, json=assignment,
    ).status_code == 403

    other_office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=headers,
        json={"name": "Site lain", "code": "PATROL-OTHER", "latitude": -6.3, "longitude": 106.9},
    )
    assert other_office.status_code == 201, other_office.text
    out_of_scope = secondary_headers(
        client, seed, email="korlap-other@example.com", roles=["korlap"],
        office_id=other_office.json()["id"],
    )
    assert client.post(
        "/api/v1/guard/route-assignments", headers=out_of_scope, json=assignment,
    ).status_code == 403

    danru = secondary_headers(
        client, seed, email="danru-patrol@example.com", roles=["squad_leader"],
        office_id=office_id,
    )
    assigned = client.post(
        "/api/v1/guard/route-assignments",
        headers=danru,
        json=assignment,
    )
    assert assigned.status_code == 201, assigned.text
    attendance_path = f"/api/v1/guard/team-attendance?duty_date={duty_date.isoformat()}"
    attendance = client.get(attendance_path, headers=danru)
    assert attendance.status_code == 200, attendance.text
    person = next(row for row in attendance.json() if row["employee_id"] == employee["employee_id"])
    assert person["status"] == "not_checked_in"
    assert person["check_in"] is None
    assert client.get(attendance_path, headers=out_of_scope).json() == []
    assert client.get(attendance_path, headers=employee["headers"]).status_code == 403

    korlap = secondary_headers(
        client, seed, email="korlap-patrol@example.com", roles=["korlap"],
        office_id=office_id,
    )
    assert client.post(
        "/api/v1/guard/route-assignments", headers=korlap, json=assignment,
    ).status_code == 409

    scanned = client.post(
        "/api/v1/guard/scans",
        headers=employee["headers"],
        json={
            "checkpoint_id": second,
            "scan_method": "qr",
            "scan_token": "qr-token-LOBBY-long",
            "finding_status": "incident",
            "latitude": -6.2,
            "longitude": 106.8,
            "gps_accuracy_meters": 5,
            "scanned_at": datetime.combine(duty_date, time(2, 0), tzinfo=timezone.utc).isoformat(),
            "idempotency_key": "scan-lobby-coverage-1",
        },
    )
    assert scanned.status_code == 201, scanned.text
    triage_path = f"/api/v1/guard/incidents/{scanned.json()['id']}/triage"
    payload = {"status": "in_progress", "priority": "urgent"}
    assert client.patch(triage_path, headers=employee["headers"], json=payload).status_code == 403
    triaged = client.patch(triage_path, headers=danru, json=payload)
    assert triaged.status_code == 200, triaged.text
    incident = client.get("/api/v1/guard/scans", params={"finding_status": "incident"}, headers=danru).json()["items"][0]
    assert (incident["incident_status"], incident["incident_priority"]) == ("in_progress", "urgent")

    mine = client.get(
        "/api/v1/guard/routes/me",
        headers=employee["headers"],
        params={"duty_date": duty_date.isoformat()},
    )
    assert mine.status_code == 200, mine.text
    payload = mine.json()
    assert payload["route"]["code"] == "RUTE-A"
    assert [row["checkpoint"]["code"] for row in payload["checkpoints"]] == ["LOBBY", "GATE"]
    assert payload["scanned_checkpoint_ids"] == [second]
    team = client.get(f"/api/v1/guard/team-status?duty_date={duty_date.isoformat()}", headers=danru)
    assert team.status_code == 200, team.text
    assert team.json()[0]["checkpoint_count"] == 2
    assert team.json()[0]["completed_checkpoint_count"] == 1


def test_finalize_records_unscanned_checkpoints_without_forcing_order(client, seed, employee):
    headers = auth_headers(client)
    office_id = employee["office_id"]
    duty_date = DUTY_DATE
    _make_security(client, seed, employee["employee_id"])
    _create_shift(seed, office_id)
    _publish_week(client, office_id, duty_date)
    first = _checkpoint(client, headers, office_id, "GATE-B")
    second = _checkpoint(client, headers, office_id, "LOBBY-B")
    route = client.post(
        "/api/v1/guard/routes", headers=headers,
        json={"office_id": office_id, "code": "RUTE-B", "name": "Rute Sore"},
    )
    assert route.status_code == 201, route.text
    route_id = route.json()["id"]
    ordered = client.put(
        f"/api/v1/guard/routes/{route_id}/checkpoints", headers=headers,
        json={"items": [
            {"checkpoint_id": first, "position": 0},
            {"checkpoint_id": second, "position": 1},
        ]},
    )
    assert ordered.status_code == 200, ordered.text
    assignment = client.post(
        "/api/v1/guard/route-assignments", headers=headers,
        json={"route_id": route_id, "employee_id": employee["employee_id"], "duty_date": duty_date.isoformat()},
    )
    assert assignment.status_code == 201, assignment.text
    assignment_id = assignment.json()["id"]

    manual = client.post(
        "/api/v1/guard/route-skips", headers=headers,
        json={"route_assignment_id": assignment_id, "checkpoint_id": first, "reason": "access_blocked", "note": "Akses ditutup"},
    )
    assert manual.status_code == 201, manual.text

    preview = client.get(f"/api/v1/guard/route-assignments/{assignment_id}/progress", headers=headers)
    assert preview.status_code == 200, preview.text
    token = {"preview_token": preview.json()["preview_token"]}
    finalized = client.post(
        f"/api/v1/guard/route-assignments/{assignment_id}/finalize", headers=headers, json=token,
    )
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["recorded_skip_count"] == 1
    assert finalized.json()["skipped_checkpoint_ids"] == [second]

    skips = client.get(
        "/api/v1/guard/route-skips", headers=headers,
        params={"route_assignment_id": assignment_id},
    ).json()
    assert {row["checkpoint_id"] for row in skips} == {first, second}
    reasons = {row["checkpoint_id"]: row["reason"] for row in skips}
    assert reasons[first] == "access_blocked"
    assert reasons[second] == "not_scanned"

    again = client.post(
        f"/api/v1/guard/route-assignments/{assignment_id}/finalize", headers=headers, json=token,
    )
    assert again.status_code == 409, again.text

    mine = client.get(
        "/api/v1/guard/routes/me", headers=employee["headers"],
        params={"duty_date": duty_date.isoformat()},
    )
    assert len(mine.json()["skipped"]) == 2


def test_route_assignment_requires_published_security_shift(client, seed, employee):
    headers = auth_headers(client)
    office_id = employee["office_id"]
    duty_date = DUTY_DATE
    _make_security(client, seed, employee["employee_id"])
    _create_shift(seed, office_id)
    route = client.post(
        "/api/v1/guard/routes", headers=headers,
        json={"office_id": office_id, "code": "RUTE-C", "name": "Rute Malam"},
    )
    assert route.status_code == 201, route.text
    payload = {
        "route_id": route.json()["id"],
        "employee_id": employee["employee_id"],
        "duty_date": duty_date.isoformat(),
    }

    unpublished = client.post("/api/v1/guard/route-assignments", headers=headers, json=payload)
    assert unpublished.status_code == 422, unpublished.text

    _publish_week(client, office_id, duty_date)
    off_day = client.put(
        "/api/v1/shift-matrix/cell", headers=headers,
        json={"office_id": office_id, "employee_id": employee["employee_id"],
              "work_date": duty_date.isoformat(), "shift_id": None},
    )
    assert off_day.status_code == 200, off_day.text
    off = client.post("/api/v1/guard/route-assignments", headers=headers, json=payload)
    assert off.status_code == 422, off.text


def test_security_schedule_lists_only_published_security_shifts(client, seed, employee):
    headers = auth_headers(client)
    office_id = employee["office_id"]
    duty_date = DUTY_DATE
    _make_security(client, seed, employee["employee_id"])
    _create_shift(seed, office_id)
    params = {"office_id": office_id, "duty_date": duty_date.isoformat()}

    before = client.get("/api/v1/guard/security-schedule", headers=headers, params=params)
    assert before.status_code == 200, before.text
    assert before.json() == []

    _publish_week(client, office_id, duty_date)
    after = client.get("/api/v1/guard/security-schedule", headers=headers, params=params)
    assert after.status_code == 200, after.text
    assert [row["employee_id"] for row in after.json()] == [employee["employee_id"]]
    assert after.json()[0]["position_name"] == "Security Guard"
    assert after.json()[0]["shift_name"] == "Pagi"


def test_checkpoint_scan_photo_is_persisted_with_storage_metadata(client, seed, employee):
    headers = auth_headers(client)
    office_id = employee["office_id"]
    checkpoint = _checkpoint(client, headers, office_id, "PHOTO-GATE")

    buffer = io.BytesIO()
    Image.new("RGB", (80, 80), color="blue").save(buffer, format="JPEG")
    photo_b64 = base64.b64encode(buffer.getvalue()).decode()

    payload = {
        "checkpoint_id": checkpoint,
        "scan_method": "qr",
        "scan_token": "qr-token-PHOTO-GATE-long",
        "finding_status": "normal",
        "photo_base64": photo_b64,
        "latitude": -6.2,
        "longitude": 106.8,
        "gps_accuracy_meters": 5,
        "scanned_at": datetime.combine(DUTY_DATE, time(9, 0), tzinfo=timezone.utc).isoformat(),
        "idempotency_key": "scan-photo-metadata-1",
    }

    def scan(**changes):
        return client.post("/api/v1/guard/scans", headers=employee["headers"], json={**payload, **changes})

    scanned = scan()
    assert scanned.status_code == 201, scanned.text
    assert scan().json()["id"] == scanned.json()["id"]
    assert scan(note="changed").status_code == 409

    async def load():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            from app.models.entities import PatrolScan
            return await db.scalar(select(PatrolScan).where(
                PatrolScan.idempotency_key == "scan-photo-metadata-1"
            ))

    scan = asyncio.run(load())
    assert scan.photo_storage_backend == "local"
    assert scan.photo_storage_key and scan.photo_storage_key.startswith(f"v2/patrol/{seed['org'].id}/")
    assert scan.photo_byte_size == len(buffer.getvalue())
    assert scan.photo_sha256 is not None

    listed = client.get(
        "/api/v1/guard/scans", headers=headers,
        params={"office_id": office_id, "date_from": DUTY_DATE.isoformat(), "date_to": DUTY_DATE.isoformat()},
    )
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json()["items"] if item["id"] == str(scan.id))
    assert row["photo_url"] is None


def test_employee_without_route_gets_not_found(client, seed, employee):
    mine = client.get(
        "/api/v1/guard/routes/me",
        headers=employee["headers"],
        params={"duty_date": DUTY_DATE.isoformat()},
    )
    assert mine.status_code == 404, mine.text


def test_night_patrol_uses_snapshot_and_safe_finalize_preview(client, seed, employee, monkeypatch):
    from zoneinfo import ZoneInfo

    admin, guard = auth_headers(client), employee["headers"]
    office_id = employee["office_id"]
    _make_security(client, seed, employee["employee_id"])
    _create_shift(seed, office_id, night=True)
    _publish_week(client, office_id, DUTY_DATE)
    codes = ["NIGHT-A", "NIGHT-B", "NIGHT-C"]
    points = [_checkpoint(client, admin, office_id, code) for code in codes]
    path = "/api/v1/guard/routes"
    route = client.post(path, headers=admin, json={"office_id": office_id, "code": "NIGHT", "name": "Patroli Malam"})
    assert route.status_code == 201, route.text
    route_id = route.json()["id"]
    assignment_path = "/api/v1/guard/route-assignments"
    request_body = {"route_id": route_id, "employee_id": employee["employee_id"], "duty_date": DUTY_DATE.isoformat()}
    assert client.post(assignment_path, headers=admin, json=request_body).status_code == 422

    def set_order(ids):
        result = client.put(f"{path}/{route_id}/checkpoints", headers=admin, json={"items": [
            {"checkpoint_id": point, "position": index} for index, point in enumerate(ids)
        ]})
        assert result.status_code == 200, result.text

    set_order(points)
    request_body.update(planned_start=f"{DUTY_DATE.isoformat()}T22:00:00+07:00",
                        planned_end=f"{(DUTY_DATE + timedelta(days=1)).isoformat()}T04:00:00+07:00")
    result = client.post(assignment_path, headers=admin, json=request_body)
    assert result.status_code == 201, result.text
    assignment = result.json()
    assert assignment["checkpoint_total"] == 3
    assignment_id = assignment["id"]
    progress_path = f"{assignment_path}/{assignment_id}/progress"
    finalize_path = f"{assignment_path}/{assignment_id}/finalize"
    assert client.get(progress_path, headers=guard).status_code == 403
    old_preview = client.get(progress_path, headers=admin).json()["preview_token"]
    set_order([points[2], points[0]])
    tz = ZoneInfo("Asia/Jakarta")
    mine = client.get(f"{path}/me", headers=guard, params={"duty_date": DUTY_DATE.isoformat()}).json()
    assert [row["checkpoint"]["id"] for row in mine["checkpoints"]] == points

    def scan(index, day, hour, key, *, explicit=True):
        payload = {
            "checkpoint_id": points[index], "scan_method": "qr",
            "scan_token": f"qr-token-{codes[index]}-long", "finding_status": "normal",
            "latitude": -6.2, "longitude": 106.8, "gps_accuracy_meters": 5,
            "scanned_at": datetime.combine(day, time(hour), tz).isoformat(),
            "idempotency_key": key,
        }
        if explicit:
            payload["route_assignment_id"] = assignment_id
        return client.post("/api/v1/guard/scans", headers=guard, json=payload)

    after_midnight = DUTY_DATE + timedelta(days=1)
    with monkeypatch.context() as patch:
        from app.guard import service
        patch.setattr(service, "_now", lambda: datetime.combine(after_midnight, time(1), tz))
        active = client.get(f"{path}/me", headers=guard, params={
            "duty_date": after_midnight.isoformat(), "active": True,
        })
        assert active.status_code == 200, active.text
        assert active.json()["assignment_id"] == assignment_id
    results = [scan(0, DUTY_DATE, 23, "night-scan-a"),
               scan(1, after_midnight, 1, "night-scan-b", explicit=False),
               scan(1, after_midnight, 2, "night-repeat-b")]
    assert all(response.status_code == 201 for response in results), [response.text for response in results]
    assert all(response.json()["route_assignment_id"] == assignment_id for response in results)
    assert scan(2, after_midnight, 6, "night-outside").status_code == 422
    assert client.post(finalize_path, headers=admin, json={"preview_token": old_preview}).status_code == 409

    preview = client.get(progress_path, headers=admin).json()
    assert [point["status"] for point in preview["checkpoints"]] == ["scanned", "scanned", "missing"]
    finalized = client.post(finalize_path, headers=admin, json={"preview_token": preview["preview_token"]})
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["skipped_checkpoint_ids"] == [points[2]]
    final_status = client.get(progress_path, headers=admin).json()
    assert final_status["finalized_at"] and final_status["finalized_by"]
    assert [point["status"] for point in final_status["checkpoints"]] == ["scanned", "scanned", "skipped"]
    assert scan(2, after_midnight, 3, "night-finalized").status_code == 409
    second = client.post(assignment_path, headers=admin, json={
        **request_body, "planned_start": f"{after_midnight.isoformat()}T04:00:00+07:00",
        "planned_end": f"{after_midnight.isoformat()}T06:00:00+07:00",
    })
    assert second.status_code == 201, second.text
    base = "/api/v1/guard"
    from app.models.entities import ClientCompany, ClientServiceContract

    async def add_contracts():
        async with AsyncSession(engine) as db:
            companies = []
            for code, line, day in [("A", "security", DUTY_DATE), ("B", "security", after_midnight),
                                    ("C", "cleaning", DUTY_DATE)]:
                company = ClientCompany(name=code, code=code, organization_id=seed["org"].id)
                db.add(company)
                await db.flush()
                companies.append(str(company.id))
                db.add(ClientServiceContract(organization_id=seed["org"].id, client_company_id=company.id,
                    office_id=UUID(office_id), service_line=line, start_date=day, end_date=day))
            await db.commit()
            return companies

    first, next_day, cleaning = asyncio.run(add_contracts())
    office_filters = {"office_id": office_id, "shift_id": assignment["shift_id"], "client_id": first}
    board = client.get(f"{base}/monitoring/rounds", headers=admin,
                       params={**office_filters, "duty_date": DUTY_DATE.isoformat()})
    assert board.status_code == 200, board.text
    assert {item["id"] for item in board.json()["clients"]} == {first, next_day}
    assert [row["id"] for row in board.json()["rounds"]] == [assignment_id, second.json()["id"]]
    assert board.json()["rounds"][0]["scanned_count"] == 2  # Three scan events, two unique points.
    period_filters = {**office_filters, "date_from": DUTY_DATE.isoformat(), "date_to": DUTY_DATE.isoformat()}
    history = client.get(f"{base}/scans", headers=admin, params={**period_filters, "duty_basis": True})
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 3
    assert sum(row["after_duty_date"] for row in history.json()["items"]) == 2
    assert {row["assignment_id"] for row in history.json()["items"]} == {assignment_id}
    assert client.get(f"{base}/scans", headers=admin, params={
        **period_filters, "duty_basis": True, "shift_id": str(uuid4()),
    }).json()["total"] == 0
    summary = client.get(f"{base}/monitoring/summary", headers=admin, params=period_filters)
    assert summary.status_code == 200, summary.text
    assert summary.json()["sites"][0]["scanned"] == 2
    assert summary.json()["sites"][0]["rounds"] == 2
    export = client.get(f"{base}/monitoring/export", headers=admin, params={**period_filters, "kind": "scans"})
    assert export.status_code == 200, export.text
    assert export.headers["content-type"].startswith("text/csv")
    assert assignment_id in export.text
    for key in (next_day, cleaning, str(uuid4())):
        filters = {**period_filters, "client_id": key}
        assert not client.get(f"{base}/monitoring/rounds", headers=admin,
                              params={**filters, "duty_date": DUTY_DATE}).json()["rounds"]
        assert not client.get(f"{base}/monitoring/summary", headers=admin, params=filters).json()["sites"]
        assert client.get(f"{base}/scans", headers=admin, params={**filters, "duty_basis": True}).json()["total"] == 0
        assert assignment_id not in client.get(f"{base}/monitoring/export", headers=admin,
                                               params={**filters, "kind": "scans"}).text
    assert client.get(f"{base}/monitoring/export", headers=guard, params=period_filters).status_code == 403



def test_shift_operations_multiple_rounds_and_replacement(client, seed, employee, monkeypatch):
    from app.models.entities import Employee, RosterPost
    from tests.conftest import ADMIN_PASSWORD

    admin, guard = auth_headers(client), employee["headers"]
    office_id = employee["office_id"]
    org_id = seed["org"].id
    _make_security(client, seed, employee["employee_id"])

    async def add_post_and_get_position():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            worker = await db.get(Employee, UUID(employee["employee_id"]))
            post = RosterPost(organization_id=org_id, office_id=UUID(office_id), name="Pintu Utama", code="GATE")
            db.add(post)
            await db.commit()
            return str(post.id), str(worker.position_id)

    post_id, position_id = asyncio.run(add_post_and_get_position())
    email = "relief-guard@example.com"
    relief = client.post(f"/api/v1/employees?organization_id={org_id}", headers=admin, json={
        "employee_number": "SEC-RELIEF", "full_name": "Petugas Pengganti", "email": email,
        "office_ids": [office_id], "primary_office_id": office_id, "position_id": position_id,
    })
    assert relief.status_code == 201, relief.text
    relief_id = relief.json()["id"]
    account = client.post(f"/api/v1/employees/{relief_id}/account", headers=admin, json={
        "email": email, "password": ADMIN_PASSWORD, "roles": [{"name": "employee", "organization_id": str(org_id)}],
    })
    assert account.status_code == 200, account.text
    replacement_headers = auth_headers(client, email)
    _create_shift(seed, office_id)
    _publish_week(client, office_id, DUTY_DATE)

    path = "/api/v1/guard"
    day = DUTY_DATE.isoformat()
    params = {"office_id": office_id, "duty_date": day}
    board = client.get(f"{path}/shift-operations", headers=admin, params=params)
    assert board.status_code == 200, board.text
    shift_id = board.json()["schedule"][0]["shift_id"]
    assert client.get(f"{path}/shift-operations", headers=guard, params=params).status_code == 403
    route = client.post(f"{path}/routes", headers=admin, json={"office_id": office_id, "name": "Uji Putaran", "code": "ROUND"})
    assert route.status_code == 201, route.text
    route_id = route.json()["id"]
    points = [_checkpoint(client, admin, office_id, code) for code in ("RD-A", "RD-B")]
    assert client.put(f"{path}/routes/{route_id}/checkpoints", headers=admin,
                      json={"items": [{"checkpoint_id": point, "position": i} for i, point in enumerate(points)]}).status_code == 200

    def window(start, end):
        return {"planned_start": f"{day}T{start}:00+07:00", "planned_end": f"{day}T{end}:00+07:00"}

    assignments = f"{path}/route-assignments"
    common = {"route_id": route_id, "duty_date": day, "shift_id": shift_id}

    def create(start, end, worker):
        return client.post(assignments, headers=admin, json={**common, **window(start, end), "employee_id": worker})

    worker = employee["employee_id"]
    first = create("07:00", "08:00", worker)
    second = create("08:00", "09:00", worker)
    vacant = create("09:00", "10:00", None)
    assert [r.status_code for r in (first, second, vacant)] == [201] * 3, [r.text for r in (first, second, vacant)]
    first_id = first.json()["id"]
    assert create("07:30", "08:30", worker).status_code == 409
    assert create("06:30", "07:30", worker).status_code == 422

    def post_duty(start, end):
        return client.post(f"{path}/post-duties", headers=admin, json={
            "office_id": office_id, "post_id": post_id, "shift_id": shift_id, "duty_date": day,
            "employee_id": worker, **window(start, end),
        })

    assert post_duty("08:30", "09:30").status_code == 409
    duty = post_duty("10:00", "11:00")
    assert duty.status_code == 201, duty.text
    scan = client.post(f"{path}/scans", headers=guard, json={
        "checkpoint_id": points[0], "scan_method": "qr", "scan_token": "qr-token-RD-A-long",
        "finding_status": "normal", "latitude": -6.2, "longitude": 106.8,
        "gps_accuracy_meters": 5, "scanned_at": f"{day}T07:30:00+07:00",
        "idempotency_key": "p1-original-scan", "route_assignment_id": first_id,
    })
    assert scan.status_code == 201, scan.text
    change = {"employee_id": relief_id, "expected_employee_id": worker, "reason": "Pergantian petugas uji"}
    assignee_path = f"{assignments}/{first_id}/assignee"
    options_path = f"{assignee_path}-options"
    assert client.get(options_path, headers=guard).status_code == 403
    assert client.get(f"{path}/manageable-rounds", headers=guard, params={"duty_date": day}).status_code == 403
    options = client.get(options_path, headers=admin)
    assert options.status_code == 200, options.text
    assert options.json() == {"employee_id": worker, "workers": [{"id": relief_id, "name": "Petugas Pengganti"}]}
    from app.guard import service

    monkeypatch.setattr(service, "_now", lambda: datetime.fromisoformat(f"{day}T07:31:00+07:00"))
    manageable = client.get(f"{path}/manageable-rounds", headers=admin, params={"duty_date": day})
    assert manageable.status_code == 200, manageable.text
    assert first_id in {row["id"] for row in manageable.json()}
    before_replacement = client.get(f"{assignments}/{first_id}/progress", headers=admin).json()["preview_token"]
    changed = client.patch(assignee_path, headers=admin, json=change)
    assert changed.status_code == 200, changed.text
    assert changed.json()["reassignment_history"][0]["previous_employee_id"] == worker
    assert client.patch(assignee_path, headers=admin, json=change).status_code == 409
    assert client.post(f"{assignments}/{first_id}/finalize", headers=admin,
                       json={"preview_token": before_replacement}).status_code == 409

    def my_rounds(headers):
        response = client.get(f"{path}/routes/me/rounds", headers=headers, params={"duty_date": day})
        assert response.status_code == 200, response.text
        return response.json()

    assert [row["assignment_id"] for row in my_rounds(guard)] == [second.json()["id"]]
    replacement_rounds = my_rounds(replacement_headers)
    assert replacement_rounds[0]["assignment_id"] == first_id
    assert replacement_rounds[0]["scanned_checkpoint_ids"] == [points[0]]
    updated_board = client.get(f"{path}/shift-operations", headers=admin, params=params).json()
    assert [row["employee_id"] for row in updated_board["rounds"]] == [relief_id, worker, None]
    assert updated_board["post_duties"][0]["id"] == duty.json()["id"]
    assert "needs_worker" in updated_board["attention"][vacant.json()["id"]]

    from app.models.entities import PatrolScan

    async def original_scanner():
        async with AsyncSession(engine) as db:
            return await db.scalar(select(PatrolScan.employee_id).where(PatrolScan.route_assignment_id == UUID(first_id)))

    assert str(asyncio.run(original_scanner())) == worker


def test_checkpoint_catalog_and_round_pattern_preserve_existing_operations(client, seed, employee, monkeypatch):
    from zoneinfo import ZoneInfo
    from app.guard import service

    office_id = employee["office_id"]
    worker = employee["employee_id"]
    admin, guard = auth_headers(client), employee["headers"]
    _make_security(client, seed, worker)
    _create_shift(seed, office_id, night=True)
    _publish_week(client, office_id, DUTY_DATE)
    tz = ZoneInfo("Asia/Jakarta")
    next_day = DUTY_DATE + timedelta(days=1)
    start_clock = datetime.combine(DUTY_DATE, time(20), tz)
    monkeypatch.setattr(service, "_now", lambda: start_clock)
    path = "/api/v1/guard"
    point = _checkpoint(client, admin, office_id, "P2-GATE")
    route = client.post(f"{path}/routes", headers=admin, json={
        "office_id": office_id, "name": "Rute Uji P2", "code": "P2", "status": "draft",
    })
    assert route.status_code == 201, route.text
    route_id = route.json()["id"]
    route_path = f"{path}/routes/{route_id}"
    assert client.patch(route_path, headers=admin, json={"status": "active"}).status_code == 422
    assert client.put(f"{route_path}/checkpoints", headers=admin, json={
        "items": [{"checkpoint_id": point, "position": 0}],
    }).status_code == 200
    assert client.patch(route_path, headers=admin, json={"status": "active"}).status_code == 200

    params = {"office_id": office_id, "search": "P2-GATE"}
    catalog = client.get(f"{path}/checkpoints/catalog", headers=admin, params=params)
    assert catalog.status_code == 200, catalog.text
    item = catalog.json()["items"][0]
    assert item["routes"][0]["id"] == route_id
    assert "qr_token_hash" not in item
    assert client.get(f"{path}/checkpoints/catalog", headers=guard, params=params).status_code == 403
    checkpoint_path = f"{path}/checkpoints/{point}"
    assert client.post(f"{checkpoint_path}/verify-label", headers=admin, json={"token": "incorrect-qr"}).status_code == 422
    assert client.post(f"{checkpoint_path}/verify-label", headers=admin, json={"token": "qr-token-P2-GATE-long"}).status_code == 200

    day = DUTY_DATE.isoformat()
    shift = client.get(f"{path}/security-schedule", headers=admin, params={"office_id": office_id, "duty_date": day}).json()[0]["shift_id"]
    source = client.post(f"{path}/route-assignments", headers=admin, json={
        "route_id": route_id, "shift_id": shift, "duty_date": day, "employee_id": worker,
        "planned_start": f"{day}T23:30:00+07:00", "planned_end": f"{next_day.isoformat()}T01:00:00+07:00",
    })
    assert source.status_code == 201, source.text
    source_id = source.json()["id"]
    impact = client.get(f"{checkpoint_path}/impact", headers=admin)
    assert impact.status_code == 200, impact.text
    assert [row["id"] for row in impact.json()["assignments"]] == [source_id]
    assert client.patch(checkpoint_path, headers=admin, json={"status": "inactive"}).status_code == 409
    assert client.patch(checkpoint_path, headers=admin, json={"latitude": -6.3}).status_code == 409
    assert client.patch(checkpoint_path, headers=admin, json={"name": "Nama baru"}).status_code == 200

    pattern = {"office_id": office_id, "source_date": day, "source_shift_id": shift,
               "target_date": next_day.isoformat(), "target_shift_id": shift}
    preview_path = f"{path}/round-pattern/preview"
    preview = client.post(preview_path, headers=admin, json=pattern)
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["rounds"][0]["planned_start"] == f"{next_day.isoformat()}T23:30:00+07:00"
    assert data["rounds"][0]["planned_end"] == f"{(next_day + timedelta(days=1)).isoformat()}T01:00:00+07:00"
    copy_path = f"{path}/round-pattern/copy"
    copy = {**pattern, "workers": {source_id: worker}, "preview_token": data["preview_token"]}
    result = client.post(copy_path, headers=admin, json=copy)
    assert result.status_code == 200, result.text
    copied_id = result.json()["copied"][0]["assignment_id"]
    assert client.post(copy_path, headers=admin, json=copy).status_code == 409
    new_preview = client.post(preview_path, headers=admin, json=pattern).json()
    assert new_preview["rounds"][0]["already_exists"]
    repeated = client.post(copy_path, headers=admin, json={**copy, "preview_token": new_preview["preview_token"]})
    assert repeated.status_code == 200, repeated.text
    assert not repeated.json()["copied"]
    assert repeated.json()["skipped"][0]["source_id"] == source_id
    destination = client.get(f"{path}/route-assignments", headers=admin, params={
        "office_id": office_id, "duty_date": next_day.isoformat(),
    }).json()
    assert [row["id"] for row in destination] == [copied_id]

    exception_params = {"office_id": office_id, "duty_date": day}
    monitor = f"{path}/round-exceptions"
    assert client.get(monitor, headers=admin, params=exception_params).json() == []
    assert client.get(monitor, headers=guard, params=exception_params).status_code == 403
    monkeypatch.setattr(service, "_now", lambda: datetime.combine(next_day + timedelta(days=2), time(8), tz))
    response = client.get(monitor, headers=admin, params=exception_params)
    assert response.status_code == 200, response.text
    assert response.json()[0]["exceptions"] == ["late", "needs_review"]
    assert client.patch(checkpoint_path, headers=admin, json={"status": "inactive"}).status_code == 200
    routes = client.get(f"{path}/routes", headers=admin, params={"office_id": office_id}).json()
    assert routes[0]["checkpoint_count"] == 0


def test_weekly_patrol_planning_preserves_existing_rounds(client, seed, employee, monkeypatch):
    from zoneinfo import ZoneInfo

    from app.guard import service

    duty_date = date(2037, 6, 3)  # Wednesday before the night shift starts

    monkeypatch.setattr(service, "_now", lambda: datetime.combine(duty_date, time(20), ZoneInfo("Asia/Jakarta")))
    admin = auth_headers(client)
    office_id = employee["office_id"]
    worker = employee["employee_id"]
    _make_security(client, seed, worker)
    _create_shift(seed, office_id, night=True)
    _publish_week(client, office_id, duty_date)
    path = "/api/v1/guard"
    point = _checkpoint(client, admin, office_id, "WEEKLY-QR")
    route = client.post(f"{path}/routes", headers=admin, json={
        "office_id": office_id, "name": "Rute Mingguan", "code": "WEEKLY", "status": "draft",
    }).json()
    route_id = route["id"]
    route_path = f"{path}/routes/{route_id}"
    assert client.put(f"{route_path}/checkpoints", headers=admin, json={
        "items": [{"checkpoint_id": point, "position": 0}],
    }).status_code == 200
    assert client.patch(route_path, headers=admin, json={"status": "active"}).status_code == 200

    duty_day = duty_date.isoformat()
    shift = client.get(f"{path}/security-schedule", headers=admin, params={
        "office_id": office_id, "duty_date": duty_day,
    }).json()[0]["shift_id"]
    params = {"office_id": office_id, "shift_id": shift}
    params_path = f"{path}/weekly-pattern"
    rules = {"rounds": [
        {"route_id": route_id, "offset_minutes": 300, "duration_minutes": 45},
        {"route_id": route_id, "offset_minutes": 320, "duration_minutes": 45},
    ]}
    assert client.put(params_path, headers=employee["headers"], params=params, json=rules).status_code == 403
    response = client.put(params_path, headers=admin, params=params, json=rules)
    assert response.status_code == 200, response.text
    assert client.get(params_path, headers=admin, params=params).json() == rules
    week = {"office_id": office_id, "week_start": (duty_date - timedelta(days=duty_date.weekday())).isoformat()}
    response = client.post(f"{path}/weekly-planning/preview", headers=admin, json=week)
    assert response.status_code == 200, response.text
    result = response.json()
    rounds = [row for row in result["rounds"] if row["duty_date"] == duty_day]
    first, second = rounds
    assert len(result["rounds"]) > len(rounds)
    assert first["employee_id"] == worker
    assert second["employee_id"] is None
    assert datetime.fromisoformat(first["planned_start"]).date() > duty_date
    payload = {**week, "preview_token": result["preview_token"], "workers": {first["id"]: worker, second["id"]: None}}
    response = client.post(f"{path}/weekly-planning/apply", headers=admin, json=payload)
    assert response.status_code == 200, response.text
    assert len(response.json()["created"]) == 2

    payload["workers"][second["id"]] = worker
    response = client.post(f"{path}/weekly-planning/apply", headers=admin, json=payload)
    assert response.status_code == 200, response.text
    assert not response.json()["created"]
    assert len(response.json()["skipped"]) == 2
    saved = client.get(f"{path}/route-assignments", headers=admin, params={
        "office_id": office_id, "duty_date": duty_day,
    }).json()
    assert len(saved) == 2
    assert {row["employee_id"] for row in saved} == {worker, None}


    # A genuine roster revision prepares a fresh patrol draft and invalidates older previews.
    changed = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
        "office_id": office_id, "employee_id": worker, "work_date": duty_day, "shift_id": None,
    })
    assert changed.status_code == 200, changed.text
    published = client.post("/api/v1/shift-matrix/publish", headers=admin, json={**week, "expected_updated_at": changed.json()["updated_at"]})
    assert published.status_code == 200, published.text
    assert client.post(f"{path}/weekly-planning/apply", headers=admin, json=payload).status_code == 409
    draft = client.post(f"{path}/weekly-planning/preview", headers=admin, json=week).json()
    assert draft["draft_published_at"]
    assert all(row["duty_date"] != duty_day for row in draft["rounds"])
    board = client.get(f"{path}/shift-operations", headers=admin, params={
        "office_id": office_id, "duty_date": duty_day,
    }).json()
    assigned = next(row for row in saved if row["employee_id"] == worker)
    assert board["attention"][assigned["id"]] == ["roster_changed"]
    assert len(board["rounds"]) == 2

    # An effective-dated revision uses the new intervals only on its effective dates.
    tomorrow = (duty_date + timedelta(days=1)).isoformat()
    revised = {"rounds": [
        {"route_id": route_id, "offset_minutes": 30, "duration_minutes": 30},
        {"route_id": route_id, "offset_minutes": 90, "duration_minutes": 30},
    ]}
    assert client.put(params_path, headers=admin, params=params, json={
        **revised, "effective_from": tomorrow,
    }).status_code == 200
    assert client.get(params_path, headers=admin, params=params).json() == rules
    assert client.get(params_path, headers=admin, params={**params, "as_of": tomorrow}).json() == revised
    history = client.get(f"{params_path}/history", headers=admin, params=params)
    assert history.status_code == 200, history.text
    assert [row["effective_from"] for row in history.json()] == [tomorrow, duty_day]
    overview = client.get(f"{path}/weekly-planning/summary", headers=admin, params=week)
    assert overview.status_code == 200, overview.text
    assert overview.json()["shifts"] == [{
        "shift_id": shift, "shift_name": "Pagi", "assigned": 1, "vacant": 1, "reassigned": 0, "missed": 0,
    }]

    from app.models.entities import Employee, RosterPost

    async def prepare_post():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            guard = await db.get(Employee, UUID(worker))
            post = RosterPost(organization_id=seed["org"].id, office_id=UUID(office_id), name="Pos Mingguan", code="WK")
            db.add(post)
            await db.commit()
            return str(post.id), str(guard.position_id)

    post_id, position_id = asyncio.run(prepare_post())
    relief = client.post(f"/api/v1/employees?organization_id={seed['org'].id}", headers=admin, json={
        "employee_number": "WEEKLY-RELIEF", "full_name": "Petugas Mingguan Kedua",
        "office_ids": [office_id], "primary_office_id": office_id, "position_id": position_id,
    })
    assert relief.status_code == 201, relief.text
    relief_id = relief.json()["id"]
    changed = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
        "office_id": office_id, "employee_id": relief_id, "work_date": tomorrow, "shift_id": shift,
    })
    assert changed.status_code == 200, changed.text
    assert client.post("/api/v1/shift-matrix/publish", headers=admin, json={**week, "expected_updated_at": changed.json()["updated_at"]}).status_code == 200

    def tomorrow_rounds():
        preview = client.post(f"{path}/weekly-planning/preview", headers=admin, json=week)
        assert preview.status_code == 200, preview.text
        return [row for row in preview.json()["rounds"] if row["duty_date"] == tomorrow]

    balanced = tomorrow_rounds()
    assert balanced[0]["employee_id"] == relief_id
    assert balanced[1]["employee_id"] in {worker, relief_id}
    assert datetime.fromisoformat(balanced[0]["planned_start"]).strftime("%H:%M") == "22:30"

    policy = client.put(f"/api/v1/shift-matrix/policy/{office_id}", headers=admin, json={
        "staffing_targets": [{"service_line": "security", "shift_id": shift, "destination_id": post_id, "minimum_people": 1}],
    })
    assert policy.status_code == 200, policy.text
    assert all(row["employee_id"] is None for row in tomorrow_rounds())
    post = client.post(f"{path}/post-duties", headers=admin, json={
        "office_id": office_id, "post_id": post_id, "shift_id": shift, "duty_date": tomorrow,
        "employee_id": worker, "planned_start": f"{tomorrow}T22:00:00+07:00",
        "planned_end": f"{(duty_date + timedelta(days=2)).isoformat()}T00:00:00+07:00",
    })
    assert post.status_code == 201, post.text
    assert [row["employee_id"] for row in tomorrow_rounds()] == [relief_id, relief_id]


def test_indoor_qr_with_optional_gps_and_scoped_review(client, seed, employee, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    admin, guard = auth_headers(client), employee["headers"]
    office_id = employee["office_id"]
    _make_security(client, seed, employee["employee_id"])
    _create_shift(seed, office_id)
    _publish_week(client, office_id, DUTY_DATE)
    path = "/api/v1/guard"
    token = "indoor-test-token"
    base = {"office_id": office_id, "name": "Ruang Pompa", "qr_token": token}
    assert client.post(f"{path}/checkpoints", headers=admin, json={**base, "code": "OUT"}).status_code == 422
    indoor = {**base, "verification_method": "qr_primary", "indoor_reference": "Basement B2"}
    points = []
    for payload in (
        {**indoor, "code": "B2", "requires_scan_photo": True},
        {**indoor, "code": "B1", "latitude": -6.2, "longitude": 106.8},
    ):
        response = client.post(f"{path}/checkpoints", headers=admin, json=payload)
        assert response.status_code == 201, response.text
        points.append(response.json()["id"])
    route = client.post(f"{path}/routes", headers=admin, json={
        "office_id": office_id, "name": "Patroli basement", "code": "BASEMENT",
    }).json()
    order = client.put(f"{path}/routes/{route['id']}/checkpoints", headers=admin, json={
        "items": [{"checkpoint_id": point, "position": index} for index, point in enumerate(points)],
    })
    assert order.status_code == 200
    assert order.json()[0]["checkpoint"]["verification_method"] == "qr_primary"
    scheduled = client.post(f"{path}/route-assignments", headers=admin, json={
        "route_id": route["id"], "employee_id": employee["employee_id"], "duty_date": DUTY_DATE.isoformat(),
    })
    assert scheduled.status_code == 201, scheduled.text
    assignment = scheduled.json()["id"]

    def scan(index, key, **gps):
        return client.post(f"{path}/scans", headers=guard, json={
            "route_assignment_id": assignment, "checkpoint_id": points[index], "scan_method": "qr",
            "scan_token": token, "finding_status": "normal", "idempotency_key": key,
            "scanned_at": f"{DUTY_DATE}T08:00:00+07:00", **gps,
        })

    assert scan(0, "indoor-missing-photo").status_code == 422
    buffer = io.BytesIO()
    Image.new("RGB", (80, 80), color="blue").save(buffer, format="JPEG")
    first = scan(0, "indoor-without-gps", photo_base64=base64.b64encode(buffer.getvalue()).decode())
    assert first.status_code == 201, first.text
    assert first.json()["verification_status"] == "qr_verified"
    evidence = f"{path}/scans/{first.json()['id']}/photo"
    assert client.get(evidence, headers=guard).status_code == 403
    photo = client.get(evidence, headers=admin)
    assert photo.status_code == 200 and photo.content == buffer.getvalue()
    second = scan(1, "indoor-far-away", latitude=-6.5, longitude=107.1, gps_accuracy_meters=6)
    assert second.status_code == 201, second.text
    assert second.json()["verification_status"] == "pending_review"
    assert scan(1, "indoor-repeat-without-gps").status_code == 409
    progress = f"{path}/route-assignments/{assignment}/progress"
    assert [row["status"] for row in client.get(progress, headers=admin).json()["checkpoints"]] == ["scanned", "missing"]
    review = f"{path}/scans/{second.json()['id']}/verification"
    decision = {"decision": "approve", "reason": "Lokasi dikonfirmasi oleh pengelola."}
    assert client.patch(review, headers=guard, json=decision).status_code == 403
    confirmed = client.patch(review, headers=admin, json=decision)
    assert confirmed.status_code == 200, confirmed.text
    assert [row["status"] for row in client.get(progress, headers=admin).json()["checkpoints"]] == ["scanned", "scanned"]


def test_checkpoint_field_draft_requires_independent_approval_and_audits_evidence(client, seed, employee, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    office_id = employee["office_id"]
    admin, guard = auth_headers(client), employee["headers"]
    danru = secondary_headers(client, seed, email="draft-danru@example.com", roles=["squad_leader"], office_id=office_id)
    buffer = io.BytesIO()
    Image.new("RGB", (80, 80), color="blue").save(buffer, format="JPEG")
    photo = base64.b64encode(buffer.getvalue()).decode()
    path = "/api/v1/guard/checkpoints"
    sites = client.get(f"{path}/registration-sites", headers=danru)
    assert sites.status_code == 200, sites.text
    assert [row["id"] for row in sites.json()] == [office_id]
    payload = {"office_id": office_id, "code": "FIELD-B2", "name": "Pompa Basement",
               "verification_method": "qr_primary", "indoor_reference": "B2",
               "reference_photo_base64": photo}
    assert client.post(f"{path}/drafts", headers=guard, json=payload).status_code == 403
    draft = client.post(f"{path}/drafts", headers=danru, json=payload)
    assert draft.status_code == 201, draft.text
    assert draft.json()["field_draft"] and draft.json()["status"] == "inactive"
    endpoint = f"{path}/{draft.json()['id']}"
    assert client.patch(endpoint, headers=danru, json={"status": "active"}).status_code == 409
    assert client.get(f"{endpoint}/reference-photo", headers=guard).status_code == 403
    image = client.get(f"{endpoint}/reference-photo", headers=admin)
    assert image.status_code == 200 and image.content == buffer.getvalue()
    reason = {"reason": "Letak label diperiksa."}
    assert client.post(f"{endpoint}/approve-draft", headers=danru, json=reason).status_code == 403
    approved = client.post(f"{endpoint}/approve-draft", headers=admin, json=reason)
    assert approved.status_code == 200, approved.text
    issued = approved.json()["qr_token"]
    assert client.post(f"{endpoint}/verify-label", headers=admin, json={"token": issued}).status_code == 200
    assert client.post(f"{endpoint}/approve-draft", headers=admin, json=reason).status_code == 409
    updated = client.patch(endpoint, headers=admin, json={"requires_scan_photo": True, "reason": "Ruang kritis"})
    assert updated.status_code == 200 and updated.json()["requires_scan_photo"]
    found = client.get(f"{endpoint}/history", headers=admin)
    assert found.status_code == 200 and issued not in found.text
    items = found.json()["items"]
    assert [row["action"] for row in items] == [
        "guard.checkpoint_updated", "guard.checkpoint_draft_approved", "guard.checkpoint_drafted",
    ]
    assert items[0]["after"]["reason"] == "Ruang kritis"


def test_sos_receipt_after_standby_timeout(client, employee, monkeypatch):
    from app.main import receipts, settings

    payload = dict(office_id=employee["office_id"], latitude=-6.2, longitude=106.8,
                   gps_accuracy_meters=12, triggered_at=datetime.now(timezone.utc).isoformat(),
                   idempotency_key=str(uuid4()))
    ready = False

    async def confirmed(_):
        return ready

    monkeypatch.setattr(settings, "receipt_standby", "test_slot")
    monkeypatch.setattr(receipts, "confirmed", confirmed)

    def send(**changes):
        return client.post("/api/v1/guard/sos", headers=employee["headers"], json={**payload, **changes})

    first = send()
    assert first.status_code == 503 and first.json()["code"] == "receipt_pending"
    ready = True
    retry = send()
    assert retry.status_code == 201 and retry.json()["duplicate"]
    assert send().json()["id"] == retry.json()["id"]
    assert send(latitude=0).status_code == 409


def test_sos_summary_retry_and_operator_lifecycle(client, employee):
    path = "/api/v1/admin/dashboard/sos"
    admin = auth_headers(client)
    office = employee["office_id"]
    assert client.get(path, headers=employee["headers"]).status_code == 403
    assert client.get(path, headers=admin, params={"office_id": str(uuid4())}).status_code == 403

    def summary():
        response = client.get(path, headers=admin, params={"office_id": office})
        assert response.status_code == 200, response.text
        assert "no-store" in response.headers["cache-control"]
        return response.json()

    before = summary()["active"]
    body = dict(office_id=office, latitude=-6.2, longitude=106.8, gps_accuracy_meters=12,
                triggered_at=datetime.now(timezone.utc).isoformat(), idempotency_key=str(uuid4()))
    for duplicate in (False, True):
        result = client.post("/api/v1/guard/sos", headers=employee["headers"], json=body)
        assert result.status_code == 201
        assert result.json()["duplicate"] is duplicate
        snap = summary()
        assert snap["active"] == before + 1
        assert snap["active_office_ids"] == [str(office)]
        if not duplicate:
            elapsed = datetime.fromisoformat(snap["checked_at"]) - datetime.fromisoformat(snap["latest_received_at"])
            assert 0 <= elapsed.total_seconds() < 5
    url = f"/api/v1/guard/sos/{result.json()['id']}"
    for action, expected in (("acknowledge", "acknowledged"), ("responding", "responding"), ("resolve", "resolved")):
        result = client.post(url + "/action", headers=admin, json={"action": action, "reason": "Simulasi"})
        assert result.status_code == 200, result.text
        assert client.get(url, headers=employee["headers"]).json()["status"] == expected
    assert summary()["active"] == before


def test_legacy_sos_replay_requires_all_fields_and_preserves_digest_checks(client, employee):
    from app.models.entities import SosEvent

    path = "/api/v1/guard/sos"
    now = datetime.now(timezone.utc)
    payload = {
        "office_id": employee["office_id"], "latitude": -6.2, "longitude": 106.8,
        "gps_accuracy_meters": 12, "triggered_at": now.isoformat(),
        "idempotency_key": str(uuid4()), "note": "Synthetic SOS",
    }

    def send(**changes):
        return client.post(path, headers=employee["headers"], json={**payload, **changes})

    first = send()
    assert first.status_code == 201
    event_id = first.json()["id"]

    async def update_digest(*, legacy):
        async with AsyncSession(engine) as db:
            row = await db.get(SosEvent, UUID(event_id))
            metadata = dict(row.metadata_json)
            if legacy:
                del metadata["_request_digest"]
            else:
                metadata["_request_digest"] = "invalid"
            row.metadata_json = metadata
            await db.commit()

    asyncio.run(update_digest(legacy=True))
    retry = send()
    assert retry.status_code == 201
    assert retry.json()["duplicate"] and retry.json()["id"] == event_id
    for field, value in {
        "office_id": None, "latitude": -6.3, "longitude": 106.7, "gps_accuracy_meters": 17,
        "event_type": "medical",
        "note": None, "triggered_at": (now - timedelta(seconds=1)).isoformat(),
    }.items():
        assert send(**{field: value}).status_code == 409, field
    asyncio.run(update_digest(legacy=False))
    assert send().status_code == 409
