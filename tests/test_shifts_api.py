import asyncio
from datetime import date
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import EmployeeDailyShift, Office
from tests.conftest import auth_headers, engine, secondary_headers


def _payload(code: str, **overrides) -> dict:
    payload = {
        "name": "Shift Uji",
        "code": code,
        "start_time": "07:00:00",
        "end_time": "15:00:00",
        "crosses_midnight": False,
        "break_duration_minutes": 60,
        "grace_period_minutes": 15,
        "status": "active",
    }
    payload.update(overrides)
    return payload


def _code(prefix: str = "UTS") -> str:
    return f"{prefix}{uuid4().hex[:6].upper()}"


def _create(client, headers, *, prefix: str = "UTS", **overrides):
    response = client.post(
        "/api/v1/admin/shifts",
        headers=headers,
        json=_payload(_code(prefix), **overrides),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_office(client, headers, org_id) -> dict:
    response = client.post(
        f"/api/v1/offices?organization_id={org_id}",
        headers=headers,
        json={
            "name": "Shift Ref Office",
            "code": "SR" + uuid4().hex[:5].upper(),
            "latitude": -6.2,
            "longitude": 106.8,
            "geofence_radius": 100,
            "timezone": "Asia/Jakarta",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_employee(client, headers, org_id) -> dict:
    suffix = uuid4().hex[:8]
    response = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=headers,
        json={
            "employee_number": "SHIFT-" + suffix.upper(),
            "full_name": "Shift Employee",
            "email": f"shift-{suffix}@example.com",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_admin_can_create_list_and_update_shift(client, seed):
    headers = auth_headers(client)
    code = _code()

    created = client.post("/api/v1/admin/shifts", headers=headers, json=_payload(code))
    assert created.status_code == 201, created.text
    shift_id = created.json()["id"]

    listed = client.get("/api/v1/admin/shifts", headers=headers, params={"search": code})
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == shift_id for row in listed.json()["items"])

    duplicate = client.post("/api/v1/admin/shifts", headers=headers, json=_payload(code))
    assert duplicate.status_code == 409, duplicate.text

    updated = client.patch(
        f"/api/v1/admin/shifts/{shift_id}", headers=headers, json={"status": "inactive"}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "inactive"


def test_shift_read_and_write_roles_are_enforced(client, seed, employee):
    admin = auth_headers(client)
    shift = _create(client, admin)

    detail_employee = client.get(f"/api/v1/admin/shifts/{shift['id']}", headers=employee["headers"])
    assert detail_employee.status_code == 403
    assert client.get("/api/v1/admin/shifts", headers=employee["headers"]).status_code == 403
    assert client.post(
        "/api/v1/admin/shifts", headers=employee["headers"], json=_payload(_code())
    ).status_code == 403

    supervisor = secondary_headers(
        client, seed, email=f"supervisor-{uuid4().hex[:6]}@example.com", roles=["supervisor"]
    )
    auditor = secondary_headers(
        client, seed, email=f"auditor-{uuid4().hex[:6]}@example.com", roles=["auditor"]
    )
    for headers in (supervisor, auditor):
        listed = client.get("/api/v1/admin/shifts", headers=headers)
        assert listed.status_code == 200, listed.text
        detail = client.get(f"/api/v1/admin/shifts/{shift['id']}", headers=headers)
        assert detail.status_code == 200, detail.text
        assert client.post(
            "/api/v1/admin/shifts", headers=headers, json=_payload(_code())
        ).status_code == 403
        assert client.patch(
            f"/api/v1/admin/shifts/{shift['id']}", headers=headers, json={"name": "Nope"}
        ).status_code == 403

    client_viewer = secondary_headers(
        client, seed, email=f"viewer-{uuid4().hex[:6]}@example.com", roles=["client_viewer"]
    )
    assert client.get("/api/v1/admin/shifts", headers=client_viewer).status_code == 403
    assert client.get(
        f"/api/v1/admin/shifts/{shift['id']}", headers=client_viewer
    ).status_code == 403

    hr = secondary_headers(
        client, seed, email=f"hr-{uuid4().hex[:6]}@example.com", roles=["hr_admin"]
    )
    created = _create(client, hr)
    assert created["id"]
    assert client.patch(
        f"/api/v1/admin/shifts/{created['id']}", headers=hr, json={"name": "HR Edit"}
    ).status_code == 200


def test_shift_list_scope_is_one_organization(client, seed):
    admin = auth_headers(client)
    primary = _create(client, admin, prefix="ORG1")

    other_hr = secondary_headers(
        client,
        seed,
        email=f"hr-other-{uuid4().hex[:6]}@example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    other_response = client.post(
        "/api/v1/admin/shifts", headers=other_hr, json=_payload(_code("ORG2"))
    )
    assert other_response.status_code == 201, other_response.text
    other = other_response.json()

    default_list = client.get(
        "/api/v1/admin/shifts", headers=admin, params={"page_size": 100, "search": "ORG"}
    ).json()
    assert any(row["id"] == primary["id"] for row in default_list["items"])
    assert all(row["organization_id"] == str(seed["org"].id) for row in default_list["items"])

    other_list = client.get(
        "/api/v1/admin/shifts",
        headers=admin,
        params={"page_size": 100, "search": "ORG", "organization_id": str(seed["other"].id)},
    ).json()
    assert [row["id"] for row in other_list["items"]] == [other["id"]]

    hr = secondary_headers(
        client, seed, email=f"hr-scope-{uuid4().hex[:6]}@example.com", roles=["hr_admin"]
    )
    forbidden = client.get(
        "/api/v1/admin/shifts",
        headers=hr,
        params={"organization_id": str(seed["other"].id)},
    )
    assert forbidden.status_code == 403
    assert client.get(
        f"/api/v1/admin/shifts/{other['id']}", headers=hr
    ).status_code == 403


def test_shift_list_status_filters_sorting_and_pagination(client, seed):
    admin = auth_headers(client)
    prefix = "FLT" + uuid4().hex[:4].upper()
    shift_a = _create(client, admin, prefix=prefix + "A")
    shift_b = _create(client, admin, prefix=prefix + "B")
    shift_c = _create(client, admin, prefix=prefix + "C")
    assert client.patch(
        f"/api/v1/admin/shifts/{shift_b['id']}", headers=admin, json={"status": "inactive"}
    ).status_code == 200
    assert client.patch(
        f"/api/v1/admin/shifts/{shift_c['id']}", headers=admin, json={"status": "archived"}
    ).status_code == 200

    def codes(params):
        response = client.get(
            "/api/v1/admin/shifts",
            headers=admin,
            params={"search": prefix, "page_size": 100, **params},
        )
        assert response.status_code == 200, response.text
        return [row["id"] for row in response.json()["items"]]

    assert set(codes({})) == {shift_a["id"], shift_b["id"]}
    assert codes({"status": "active"}) == [shift_a["id"]]
    assert codes({"status": "inactive"}) == [shift_b["id"]]
    assert codes({"status": "archived"}) == [shift_c["id"]]
    assert set(codes({"status": "all"})) == {shift_a["id"], shift_b["id"], shift_c["id"]}
    assert set(codes({"status": "active,archived"})) == {shift_a["id"], shift_c["id"]}

    sorted_codes = [
        row["code"]
        for row in client.get(
            "/api/v1/admin/shifts",
            headers=admin,
            params={
                "search": prefix, "status": "all", "sort_by": "code", "sort_dir": "asc",
                "page_size": 100,
            },
        ).json()["items"]
    ]
    assert sorted_codes == sorted(sorted_codes)

    page = client.get(
        "/api/v1/admin/shifts",
        headers=admin,
        params={
            "search": prefix, "status": "all", "sort_by": "code", "sort_dir": "asc",
            "page": 2, "page_size": 1,
        },
    ).json()
    assert page["total"] == 3
    assert page["pages"] == 3
    assert [row["id"] for row in page["items"]] == [shift_b["id"]]


def test_shift_lifecycle_transitions(client, seed):
    admin = auth_headers(client)
    shift = _create(client, admin)

    assert client.patch(
        f"/api/v1/admin/shifts/{shift['id']}", headers=admin, json={"status": "inactive"}
    ).json()["status"] == "inactive"
    assert client.patch(
        f"/api/v1/admin/shifts/{shift['id']}", headers=admin, json={"status": "active"}
    ).json()["status"] == "active"
    assert client.patch(
        f"/api/v1/admin/shifts/{shift['id']}", headers=admin, json={"status": "archived"}
    ).json()["status"] == "archived"

    for target in ("active", "inactive"):
        blocked = client.patch(
            f"/api/v1/admin/shifts/{shift['id']}", headers=admin, json={"status": target}
        )
        assert blocked.status_code == 409, blocked.text

    for initial_status in ("inactive", "archived"):
        rejected_create = client.post(
            "/api/v1/admin/shifts",
            headers=admin,
            json=_payload(_code(), status=initial_status),
        )
        assert rejected_create.status_code == 422, rejected_create.text


def test_shift_validation_and_normalization(client, seed):
    admin = auth_headers(client)
    code = "low" + uuid4().hex[:5]
    response = client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json=_payload(code, start_time="07:00", end_time="07:00", crosses_midnight=True,
                      break_duration_minutes=60, grace_period_minutes=15, inherit_grace=True),
    )
    assert response.status_code == 201, response.text
    shift = response.json()
    assert shift["code"] == code.upper()
    assert shift["inherit_grace"] is True
    assert shift["crosses_midnight"] is True

    day_shift = _create(client, admin)
    url = f"/api/v1/admin/shifts/{day_shift['id']}"

    assert client.patch(url, headers=admin, json={"break_duration_minutes": 480}).status_code == 422
    assert client.patch(
        url, headers=admin, json={"grace_period_minutes": 481}
    ).status_code == 422
    assert client.patch(
        url, headers=admin, json={"inherit_grace": False, "grace_period_minutes": 480}
    ).status_code == 200
    assert client.patch(
        url, headers=admin, json={"inherit_grace": True}
    ).json()["inherit_grace"] is True

    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json=_payload(_code(), start_time="08:00", end_time="16:00", crosses_midnight=True),
    ).status_code == 422
    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json={**_payload(_code()), "code": "bad code"},
    ).status_code == 422
    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json={**_payload(_code()), "name": "   "},
    ).status_code == 422

    late = _create(
        client, admin, start_time="22:00", end_time="06:00", crosses_midnight=True,
        break_duration_minutes=60,
    )
    assert late["crosses_midnight"] is True
    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json=_payload(_code(), break_duration_minutes=999),
    ).status_code == 422


def test_shift_reference_summary_and_lock(client, seed):
    admin = auth_headers(client)
    org_id = seed["org"].id
    shift = _create(client, admin)
    office = _create_office(client, admin, org_id)
    employee = _create_employee(client, admin, org_id)

    async def add_references():
        async with AsyncSession(engine) as db:
            office_row = await db.get(Office, office["id"])
            office_row.scheduling_policy = {
                "staffing_targets": [{
                    "service_line": "security",
                    "shift_id": shift["id"],
                    "destination_id": None,
                    "minimum_people": 1,
                }]
            }
            db.add(EmployeeDailyShift(
                organization_id=org_id,
                employee_id=employee["id"],
                work_date=date.today(),
                shift_id=shift["id"],
            ))
            await db.commit()

    asyncio.run(add_references())

    detail = client.get(f"/api/v1/admin/shifts/{shift['id']}", headers=admin)
    assert detail.status_code == 200, detail.text
    references = {row["type"]: row["count"] for row in detail.json()["references"]}
    assert references == {"schedule": 1, "staffing": 1}

    renamed = client.patch(
        f"/api/v1/admin/shifts/{shift['id']}",
        headers=admin,
        json={
            "name": "Nama Baru",
            "code": shift["code"],
            "start_time": shift["start_time"],
            "end_time": shift["end_time"],
            "crosses_midnight": shift["crosses_midnight"],
            "break_duration_minutes": shift["break_duration_minutes"],
            "inherit_grace": shift["inherit_grace"],
            "grace_period_minutes": shift["grace_period_minutes"],
            "status": "active",
        },
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "Nama Baru"

    assert client.patch(
        f"/api/v1/admin/shifts/{shift['id']}",
        headers=admin,
        json={"grace_period_minutes": 20},
    ).status_code == 409
    assert client.patch(
        f"/api/v1/admin/shifts/{shift['id']}",
        headers=admin,
        json={"break_duration_minutes": 30},
    ).status_code == 409
    assert client.patch(
        f"/api/v1/admin/shifts/{shift['id']}",
        headers=admin,
        json={"code": _code("NEW")},
    ).status_code == 409
    archived = client.patch(
        f"/api/v1/admin/shifts/{shift['id']}", headers=admin, json={"status": "archived"}
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"

    clean_detail = client.get(
        f"/api/v1/admin/shifts/{_create(client, admin)['id']}", headers=admin
    )
    assert clean_detail.status_code == 200
    assert clean_detail.json()["references"] == []
