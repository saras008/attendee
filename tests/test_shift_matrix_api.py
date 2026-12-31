import asyncio
from datetime import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Shift
from tests.conftest import OFFICE_FIXTURE_PAYLOAD, auth_headers, engine

WEEK_START = "2037-06-01"  # Monday


def _create_shift(seed, office_id, *, name, code, start, end):
    async def _insert():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            shift = Shift(
                office_id=office_id, organization_id=seed["org"].id, name=name, code=code,
                start_time=start, end_time=end,
            )
            db.add(shift)
            await db.commit()
            return str(shift.id)

    return asyncio.run(_insert())


def _add_employees(client, seed, office_id, count):
    admin = auth_headers(client)
    ids = []
    for index in range(count):
        response = client.post(
            f"/api/v1/employees?organization_id={seed['org'].id}",
            headers=admin,
            json={
                "employee_number": f"MTX-{index:02d}",
                "full_name": f"Matriks {index:02d}",
                "office_ids": [office_id],
                "primary_office_id": office_id,
            },
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


def _matrix_office(client, seed):
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=auth_headers(client), json=OFFICE_FIXTURE_PAYLOAD,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_matrix_can_filter_employees_by_service_line(client, seed):
    office_id = _matrix_office(client, seed)
    _create_shift(seed, office_id, name="Pagi", code="P", start=time(7, 0), end=time(15, 0))
    admin = auth_headers(client)
    for number, line in (("LINE-S", "security"), ("LINE-C", "cleaning")):
        response = client.post(
            f"/api/v1/employees?organization_id={seed['org'].id}",
            headers=admin,
            json={
                "employee_number": number,
                "full_name": number,
                "office_ids": [office_id],
                "primary_office_id": office_id,
                "service_line": line,
            },
        )
        assert response.status_code == 201, response.text

    params = {"office_id": office_id, "week_start": WEEK_START, "page_size": 20}
    security = client.get(
        "/api/v1/shift-matrix", headers=admin,
        params={**params, "service_line": "security"},
    )
    cleaning = client.get(
        "/api/v1/shift-matrix", headers=admin,
        params={**params, "service_line": "cleaning"},
    )
    assert security.status_code == 200, security.text
    assert cleaning.status_code == 200, cleaning.text
    assert security.json()["total"] == 1
    assert cleaning.json()["total"] == 1
    assert security.json()["rows"][0]["employee_number"] == "LINE-S"
    assert cleaning.json()["rows"][0]["employee_number"] == "LINE-C"

    generation = {
        "office_id": office_id, "week_start": WEEK_START, "service_line": "security",
        "search": "LINE-S", "workdays": [0, 2, 4, 5, 6],
    }
    preview = client.post("/api/v1/shift-matrix/generate", headers=admin, json={**generation, "preview": True})
    assert preview.status_code == 200, preview.text
    assert preview.json()["filled"] == 7
    untouched = client.get("/api/v1/shift-matrix", headers=admin, params=params).json()
    assert all(row["cells"] == {} for row in untouched["rows"])
    generated = client.post("/api/v1/shift-matrix/generate", headers=admin, json=generation)
    assert generated.status_code == 200, generated.text
    assert generated.json()["filled"] == 7
    matrix = client.get("/api/v1/shift-matrix", headers=admin, params=params).json()
    rows = {row["employee_number"]: row for row in matrix["rows"]}
    assert rows["LINE-C"]["cells"] == {}
    assert rows["LINE-S"]["cells"]["2037-06-02"] is None
    assert rows["LINE-S"]["cells"]["2037-06-06"] is not None
    assert matrix["affected_employees"] == 1
    assert matrix["kpi"]["incomplete_employees"] == 1

    update = client.patch(
        f"/api/v1/offices/{office_id}", headers=admin, json={"weekly_scheduled_minutes_limit": 240}
    )
    assert update.status_code == 200, update.text
    matrix = client.get("/api/v1/shift-matrix", headers=admin, params=params).json()
    security_row = next(row for row in matrix["rows"] if row["employee_number"] == "LINE-S")
    assert any("batas mingguan" in warning for warning in security_row["warnings"]["2037-06-07"])

    stale_preview = client.post(
        "/api/v1/shift-matrix/generate", headers=admin, json={**generation, "expected_filled": 7}
    )
    assert stale_preview.status_code == 409, stale_preview.text


def test_matrix_pagination_returns_distinct_pages(client, seed):
    office_id = _matrix_office(client, seed)
    _add_employees(client, seed, office_id, 3)
    headers = auth_headers(client)
    params = {"office_id": office_id, "week_start": WEEK_START, "page_size": 2}

    first = client.get("/api/v1/shift-matrix", headers=headers, params={**params, "page": 1})
    second = client.get("/api/v1/shift-matrix", headers=headers, params={**params, "page": 2})

    assert first.status_code == 200, first.text
    assert first.json()["total"] == 3
    assert first.json()["pages"] == 2
    assert len(first.json()["rows"]) == 2
    assert len(second.json()["rows"]) == 1
    assert second.json()["rows"][0]["employee_id"] not in {r["employee_id"] for r in first.json()["rows"]}


def test_cell_edit_creates_revision_and_generate_fills_rows(client, seed):
    office_id = _matrix_office(client, seed)
    (employee_id,) = _add_employees(client, seed, office_id, 1)
    morning = _create_shift(seed, office_id, name="Pagi", code="P", start=time(7), end=time(15))
    headers = auth_headers(client)
    week = {"office_id": office_id, "week_start": WEEK_START}

    generated = client.post("/api/v1/shift-matrix/generate", headers=headers, json=week)
    assert generated.status_code == 200, generated.text
    assert generated.json()["filled"] == 7

    published = client.post("/api/v1/shift-matrix/publish", headers=headers, json=week)
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"

    edit = client.put(
        "/api/v1/shift-matrix/cell", headers=headers,
        json={"office_id": office_id, "employee_id": employee_id,
              "work_date": WEEK_START, "shift_id": None},
    )
    assert edit.status_code == 200, edit.text

    matrix = client.get(
        "/api/v1/shift-matrix", headers=headers,
        params={"office_id": office_id, "week_start": WEEK_START},
    ).json()
    assert matrix["status"] == "draft"
    row = matrix["rows"][0]
    assert row["cells"][WEEK_START] is None
    assert row["cells"]["2037-06-02"] == morning


def test_non_manager_cannot_publish_or_edit(client, seed, employee):
    office_id = employee["office_id"]
    headers = employee["headers"]
    week = {"office_id": office_id, "week_start": WEEK_START}

    assert client.post("/api/v1/shift-matrix/publish", headers=headers, json=week).status_code == 403
    assert client.post("/api/v1/shift-matrix/generate", headers=headers, json=week).status_code == 403
    assert client.get(
        "/api/v1/shift-matrix", headers=headers, params={"office_id": office_id, "week_start": WEEK_START}
    ).status_code == 403


def test_self_service_reads_only_published_days(client, seed, employee):
    office_id = employee["office_id"]
    _create_shift(seed, office_id, name="Pagi", code="P", start=time(7), end=time(15))
    evening = _create_shift(seed, office_id, name="Malam", code="M", start=time(19), end=time(23))
    headers = auth_headers(client)
    week = {"office_id": office_id, "week_start": WEEK_START}
    me = employee["headers"]

    assert client.post("/api/v1/shift-matrix/generate", headers=headers, json=week).status_code == 200
    draft = client.get("/api/v1/employees/me/shift/current", headers=me, params={"on_date": WEEK_START})
    assert draft.status_code == 404

    assert client.put(
        "/api/v1/shift-matrix/cell", headers=headers,
        json={"office_id": office_id, "employee_id": employee["employee_id"],
              "work_date": WEEK_START, "shift_id": evening},
    ).status_code == 200
    assert client.post("/api/v1/shift-matrix/publish", headers=headers, json=week).status_code == 200

    monday = client.get("/api/v1/employees/me/shift/current", headers=me, params={"on_date": WEEK_START})
    assert monday.status_code == 200, monday.text
    assert monday.json()["source"] == "published_schedule"
    assert monday.json()["shift_id"] == evening
    assert monday.json()["shift_code"] == "M"
    assert monday.json()["is_off"] is False

    saturday = client.get("/api/v1/employees/me/shift/current", headers=me, params={"on_date": "2037-06-06"})
    assert saturday.status_code == 200, saturday.text
    assert saturday.json()["is_off"] is True
    assert saturday.json()["shift_id"] is None

    before_revision = client.get("/api/v1/shift-matrix", headers=headers, params=week).json()
    revised = client.put(
        "/api/v1/shift-matrix/cell", headers=headers,
        json={"office_id": office_id, "employee_id": employee["employee_id"],
              "work_date": WEEK_START, "shift_id": None},
    )
    assert revised.status_code == 200, revised.text
    revision = client.get("/api/v1/shift-matrix", headers=headers, params=week).json()
    assert revision["status"] == "draft"
    assert revision["published_at"] == before_revision["published_at"]
    assert revision["rows"][0]["cells"][WEEK_START] is None

    live = client.get("/api/v1/employees/me/shift/current", headers=me, params={"on_date": WEEK_START})
    assert live.status_code == 200
    assert live.json()["shift_id"] == evening
    stale = client.post("/api/v1/shift-matrix/publish", headers=headers, json={
        **week, "expected_updated_at": before_revision["updated_at"],
    })
    assert stale.status_code == 409, stale.text
    republished = client.post("/api/v1/shift-matrix/publish", headers=headers, json={
        **week, "expected_updated_at": revision["updated_at"],
    })
    assert republished.status_code == 200, republished.text
    live = client.get("/api/v1/employees/me/shift/current", headers=me, params={"on_date": WEEK_START})
    assert live.status_code == 200
    assert live.json()["is_off"] is True


def test_pic_publish_is_scoped_and_hr_can_approve_weekly_exception(client, seed):
    from tests.conftest import ADMIN_PASSWORD

    office_id = _matrix_office(client, seed)
    other_office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=auth_headers(client),
        json={**OFFICE_FIXTURE_PAYLOAD, "code": "OTHER-SITE"},
    ).json()["id"]
    admin = auth_headers(client)
    org_id = str(seed["org"].id)
    email = "cleaning-lead@example.com"

    def add_employee(number, service, manager_id=None):
        created = client.post(f"/api/v1/employees?organization_id={org_id}", headers=admin, json={
            "employee_number": number, "full_name": number, "service_line": service,
            "office_ids": [office_id], "primary_office_id": office_id, "manager_id": manager_id,
        })
        assert created.status_code == 201, created.text
        return created.json()["id"]

    lead = add_employee("LEAD-C", "cleaning")
    account = client.post(f"/api/v1/employees/{lead}/account", headers=admin, json={
        "email": email, "password": ADMIN_PASSWORD, "roles": [{"name": "supervisor", "organization_id": org_id}],
    })
    assert account.status_code == 200, account.text
    direct = add_employee("DIRECT-C", "cleaning", lead)
    indirect = add_employee("INDIRECT-C", "cleaning")
    security = add_employee("DIRECT-S", "security", lead)
    pic = auth_headers(client, email)

    shift_id = _create_shift(seed, office_id, name="Pagi", code="P", start=time(7), end=time(15))
    week = {"office_id": office_id, "week_start": WEEK_START}
    assert [office["id"] for office in client.get("/api/v1/shift-matrix/offices", headers=pic).json()] == [office_id]
    assert client.get("/api/v1/shift-matrix", headers=pic, params={**week, "office_id": other_office}).status_code == 403
    view = client.get("/api/v1/shift-matrix", headers=pic, params=week)
    assert view.status_code == 200, view.text
    assert [row["employee_id"] for row in view.json()["rows"]] == [direct]
    for employee_id in (indirect, security):
        assert client.put("/api/v1/shift-matrix/cell", headers=pic, json={
            "office_id": office_id, "employee_id": employee_id, "work_date": WEEK_START, "shift_id": shift_id,
        }).status_code == 404
    other_draft = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
        "office_id": office_id, "employee_id": security, "work_date": WEEK_START, "shift_id": shift_id,
    })
    assert other_draft.status_code == 200, other_draft.text
    assert client.patch(f"/api/v1/offices/{office_id}", headers=admin,
                        json={"weekly_scheduled_minutes_limit": 240}).status_code == 200
    policy = {
        "require_weekly_limit_approval": True,
        "staffing_targets": [{"service_line": "cleaning", "shift_id": shift_id, "minimum_people": 2}],
    }
    assert client.put(f"/api/v1/shift-matrix/policy/{office_id}", headers=pic, json=policy).status_code == 403
    assert client.put(f"/api/v1/shift-matrix/policy/{office_id}", headers=admin, json=policy).status_code == 200
    forbidden_selection = client.post("/api/v1/shift-matrix/generate", headers=pic, json={
        **week, "employee_ids": [indirect], "preview": True,
    })
    assert forbidden_selection.status_code == 200 and forbidden_selection.json()["filled"] == 0
    generated = client.post("/api/v1/shift-matrix/generate", headers=pic, json=week)
    assert generated.status_code == 200 and generated.json()["filled"] == 7, generated.text
    assert client.post("/api/v1/shift-matrix/publish", headers=pic, json=week).status_code == 422
    pending = client.post("/api/v1/shift-matrix/publish", headers=pic, json={**week, "reason": "Kebutuhan operasional"})
    assert pending.status_code == 200, pending.text
    assert pending.json()["status"] == "pending_approval"
    assert pending.json()["published_at"] is None
    queue = f"/api/v1/shift-matrix/exceptions/{office_id}"
    assert client.get(queue, headers=pic).status_code == 403
    assert client.get(queue, headers=admin).json()[0]["status"] == "pending"
    approved = client.post(f"{queue}/{pending.json()['request_id']}", headers=admin, json={
        "approved": True, "reason": "Sesuai kebutuhan yang disetujui",
    })
    assert approved.status_code == 200, approved.text
    assert client.get(queue, headers=admin).json()[0]["status"] == "approved"
    lead_view = client.get("/api/v1/shift-matrix", headers=pic, params=week).json()
    assert lead_view["status"] == "published"
    admin_view = client.get("/api/v1/shift-matrix", headers=admin, params=week).json()
    assert admin_view["status"] == "draft"
    assert admin_view["affected_employees"] == 1
    assert admin_view["coverage_warnings"]
    next_week = {**week, "week_start": "2037-06-08", "copy_previous": True, "workdays": [0, 5]}
    copied = client.post("/api/v1/shift-matrix/generate", headers=pic, json=next_week)
    assert copied.status_code == 200 and copied.json()["filled"] == 2, copied.text
    team = client.get("/api/v1/shift-matrix/team/today", headers=pic, params={"office_id": office_id})
    assert team.status_code == 200, team.text
    assert [member["id"] for member in team.json()["members"]] == [direct]


def test_danru_can_move_and_replace_a_today_duty(client, seed):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from tests.conftest import ADMIN_PASSWORD

    office_id = _matrix_office(client, seed)
    org_id = str(seed["org"].id)
    admin = auth_headers(client)
    email = "danru-shift@example.com"

    def create_employee(name, manager_id=None):
        result = client.post(f"/api/v1/employees?organization_id={org_id}", headers=admin, json={
            "employee_number": name, "full_name": name, "service_line": "security",
            "office_ids": [office_id], "primary_office_id": office_id, "manager_id": manager_id,
        })
        assert result.status_code == 201, result.text
        return result.json()["id"]

    lead = create_employee("DANRU")
    account = client.post(f"/api/v1/employees/{lead}/account", headers=admin, json={
        "email": email, "password": ADMIN_PASSWORD,
        "roles": [{"name": "squad_leader", "organization_id": org_id, "office_id": office_id}],
    })
    assert account.status_code == 200, account.text
    original = create_employee("PETUGAS", lead)
    replacement = create_employee("PENGGANTI", lead)
    outsider = create_employee("REGU-LAIN")
    pic = auth_headers(client, email)
    tz = ZoneInfo("Asia/Jakarta")
    day = datetime.now(tz).date()
    shift_id = _create_shift(seed, office_id, name="Pagi", code="P", start=time(7), end=time(15))
    for employee_id in (original, replacement, outsider):
        response = client.put("/api/v1/shift-matrix/cell", headers=admin, json={
            "office_id": office_id, "work_date": day.isoformat(), "employee_id": employee_id, "shift_id": shift_id,
        })
        assert response.status_code == 200, response.text
    week = {"office_id": office_id, "week_start": (day - timedelta(days=day.weekday())).isoformat()}
    publish = client.post("/api/v1/shift-matrix/publish", headers=pic, json=week)
    assert publish.status_code == 200, publish.text

    def post(code):
        response = client.post("/api/v1/roster/posts", headers=admin, json={
            "office_id": office_id, "name": code, "code": code, "service_line": "security",
        })
        assert response.status_code == 201, response.text
        return response.json()["id"]

    source, destination = post("POS-A"), post("POS-B")
    duty = client.post("/api/v1/roster/assignments", headers=admin, json={
        "office_id": office_id, "post_id": source, "employee_id": original, "shift_id": shift_id,
        "duty_date": day.isoformat(), "planned_start": datetime.combine(day, time(7), tz).isoformat(),
        "planned_end": datetime.combine(day, time(15), tz).isoformat(),
    })
    assert duty.status_code == 201, duty.text
    move = {
        "office_id": office_id, "assignment_id": duty.json()["id"],
        "expected_employee_id": original, "reason": "Perubahan pos jaga",
    }
    endpoint = "/api/v1/shift-matrix/team/change"
    assert client.post(endpoint, headers=pic, json={**move, "replacement_employee_id": outsider}).status_code == 422
    moved = client.post(endpoint, headers=pic, json={**move, "destination_id": destination})
    assert moved.status_code == 200, moved.text
    swapped = client.post(endpoint, headers=pic, json={**move, "replacement_employee_id": replacement})
    assert swapped.status_code == 200, swapped.text
    assert client.post(endpoint, headers=pic, json={**move, "replacement_employee_id": replacement}).status_code == 409
    team = client.get("/api/v1/shift-matrix/team/today", headers=pic, params={"office_id": office_id})
    assert team.status_code == 200, team.text
    members = {row["id"]: row for row in team.json()["members"]}
    assert outsider not in members
    assert not members[original]["duties"]
    assert members[replacement]["duties"][0]["label"] == "POS-B"
    assert members[replacement]["duties"][0]["replaces"] == "PETUGAS"


def test_matrix_rejects_other_site_and_stale_draft_but_allows_off(client, seed, employee):
    from tests.test_shifts_api import _create_office

    admin = auth_headers(client)
    site = employee["office_id"]
    other = _create_office(client, admin, seed["org"].id)["id"]
    local, foreign = [_create_shift(seed, x, name="Pagi", code="P", start=time(7), end=time(15))
                      for x in (site, other)]
    path = "/api/v1/shift-matrix"
    week = dict(office_id=site, week_start=WEEK_START)
    cell = dict(office_id=site, employee_id=employee["employee_id"], work_date=WEEK_START)
    matrix = client.get(path, headers=admin, params=week).json()
    assert [s["id"] for s in matrix["shifts"]] == [local]
    for template, expected in ((foreign,422),(local,200)):
        response = client.put(path+"/cell", headers=admin, json=dict(**cell, shift_id=template))
        assert response.status_code == expected, response.text
    assert client.patch("/api/v1/admin/shifts/"+local, headers=admin, json={"status":"inactive"}).status_code == 200
    assert client.post(path+"/publish", headers=admin, json=week).status_code == 422
    assert client.put(path+"/cell", headers=admin, json=dict(**cell, shift_id=None)).status_code == 200
    assert client.post(path+"/publish", headers=admin, json=week).status_code == 200
