import asyncio
from datetime import date
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import EmployeeDailyShift, Office
from tests.conftest import auth_headers, engine, secondary_headers


def _payload(office_id, code: str, **overrides) -> dict:
    payload = {
        "office_id": office_id,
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


def _create(client, office_id, headers, *, prefix: str = "UTS", **overrides):
    response = client.post(
        "/api/v1/admin/shifts",
        headers=headers,
        json=_payload(office_id, _code(prefix), **overrides),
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


def test_legacy_shift_infers_only_unambiguous_site(client, seed):
    headers = auth_headers(client)
    url = "/api/v1/admin/shifts"
    payload = _payload(None, _code())
    del payload["office_id"]
    assert client.post(url, headers=headers, json=payload).status_code == 422
    site = _create_office(client, headers, seed["org"].id)
    result = client.post(url, headers=headers, json=payload)
    assert result.status_code == 201, result.text
    assert result.json()["office_id"] == site["id"]
    _create_office(client, headers, seed["org"].id)
    assert client.post(url, headers=headers, json=payload).status_code == 422


def test_admin_can_create_list_and_update_shift(client, seed):
    headers = auth_headers(client)
    office_id = _create_office(client, headers, seed["org"].id)["id"]
    code = _code()

    created = client.post("/api/v1/admin/shifts", headers=headers, json=_payload(office_id, code))
    assert created.status_code == 201, created.text
    shift_id = created.json()["id"]

    listed = client.get("/api/v1/admin/shifts", headers=headers, params={"search": code})
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == shift_id for row in listed.json()["items"])

    duplicate = client.post("/api/v1/admin/shifts", headers=headers, json=_payload(office_id, code))
    assert duplicate.status_code == 409, duplicate.text

    updated = client.patch(
        f"/api/v1/admin/shifts/{shift_id}", headers=headers, json={"status": "inactive"}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "inactive"


def test_shift_read_and_write_roles_are_enforced(client, seed, employee):
    admin = auth_headers(client)
    office_id = _create_office(client, admin, seed["org"].id)["id"]
    shift = _create(client, office_id, admin)

    detail_employee = client.get(f"/api/v1/admin/shifts/{shift['id']}", headers=employee["headers"])
    assert detail_employee.status_code == 403
    assert client.get("/api/v1/admin/shifts", headers=employee["headers"]).status_code == 403
    assert client.post(
        "/api/v1/admin/shifts", headers=employee["headers"], json=_payload(office_id, _code())
    ).status_code == 403

    supervisor = secondary_headers(
        client, seed, email=f"supervisor-{uuid4().hex[:6]}@example.com", roles=["supervisor"]
    )
    auditor = secondary_headers(
        client, seed, email=f"auditor-{uuid4().hex[:6]}@example.com", roles=["auditor"]
    )
    assert client.get(f"/api/v1/admin/shifts/{shift['id']}", headers=supervisor).status_code == 403
    scoped = secondary_headers(client, seed, email="scoped@example.com", roles=["office_admin"], office_id=office_id)
    for headers in (scoped, auditor):
        listed = client.get("/api/v1/admin/shifts", headers=headers)
        assert listed.status_code == 200, listed.text
        detail = client.get(f"/api/v1/admin/shifts/{shift['id']}", headers=headers)
        assert detail.status_code == 200, detail.text
        assert client.post(
            "/api/v1/admin/shifts", headers=headers, json=_payload(office_id, _code())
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
    created = _create(client, office_id, hr)
    assert created["id"]
    assert client.patch(
        f"/api/v1/admin/shifts/{created['id']}", headers=hr, json={"name": "HR Edit"}
    ).status_code == 200


def test_shift_list_scope_is_one_organization(client, seed):
    admin = auth_headers(client)
    office_id = _create_office(client, admin, seed["org"].id)["id"]
    primary = _create(client, office_id, admin, prefix="ORG1")

    other_hr = secondary_headers(
        client,
        seed,
        email=f"hr-other-{uuid4().hex[:6]}@example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    other_response = client.post(
        "/api/v1/admin/shifts", headers=other_hr, json=_payload(_create_office(client, admin, seed["other"].id)["id"], _code("ORG2"))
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
    office_id = _create_office(client, admin, seed["org"].id)["id"]
    prefix = "FLT" + uuid4().hex[:4].upper()
    shift_a = _create(client, office_id, admin, prefix=prefix + "A")
    shift_b = _create(client, office_id, admin, prefix=prefix + "B")
    shift_c = _create(client, office_id, admin, prefix=prefix + "C")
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
    office_id = _create_office(client, admin, seed["org"].id)["id"]
    shift = _create(client, office_id, admin)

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
            json=_payload(office_id, _code(), status=initial_status),
        )
        assert rejected_create.status_code == 422, rejected_create.text


def test_shift_validation_and_normalization(client, seed):
    admin = auth_headers(client)
    office_id = _create_office(client, admin, seed["org"].id)["id"]
    code = "low" + uuid4().hex[:5]
    response = client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json=_payload(office_id, code, start_time="07:00", end_time="07:00", crosses_midnight=True,
                      break_duration_minutes=60, grace_period_minutes=15, inherit_grace=True),
    )
    assert response.status_code == 201, response.text
    shift = response.json()
    assert shift["code"] == code.upper()
    assert shift["inherit_grace"] is True
    assert shift["crosses_midnight"] is True

    day_shift = _create(client, office_id, admin)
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
        json=_payload(office_id, _code(), start_time="08:00", end_time="16:00", crosses_midnight=True),
    ).status_code == 422
    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json={**_payload(office_id, _code()), "code": "bad code"},
    ).status_code == 422
    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json={**_payload(office_id, _code()), "name": "   "},
    ).status_code == 422

    late = _create(
        client, office_id, admin, start_time="22:00", end_time="06:00", crosses_midnight=True,
        break_duration_minutes=60,
    )
    assert late["crosses_midnight"] is True
    assert client.post(
        "/api/v1/admin/shifts",
        headers=admin,
        json=_payload(office_id, _code(), break_duration_minutes=999),
    ).status_code == 422


def test_shift_reference_summary_and_lock(client, seed):
    admin = auth_headers(client)
    office_id = _create_office(client, admin, seed["org"].id)["id"]
    org_id = seed["org"].id
    shift = _create(client, office_id, admin)
    office = {"id": office_id}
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
        f"/api/v1/admin/shifts/{_create(client, office_id, admin)['id']}", headers=admin
    )
    assert clean_detail.status_code == 200
    assert clean_detail.json()["references"] == []


def test_site_copy_conflicts_and_ownership(client, seed):
    admin = auth_headers(client)
    a, b, c = [_create_office(client, admin, seed["org"].id)["id"] for _ in range(3)]
    source = _create(client, a, admin)
    url = "/api/v1/admin/shifts"
    assert client.patch(f"{url}/{source['id']}", headers=admin, json={"office_id": b}).status_code == 422
    assert client.post(url, headers=admin, json=_payload(b, source["code"])).status_code == 201
    data = {"source_office_id": a, "office_ids": [b,c], "shift_ids": [source["id"]]}
    preview = client.post(url+"/copy", headers=admin, json=data)
    assert preview.status_code == 200, preview.text
    assert sum(bool(row["reason"]) for row in preview.json()) == 1
    assert not any(row["created_id"] for row in preview.json())
    data["preview"] = False
    result = client.post(url+"/copy", headers=admin, json=data)
    assert result.status_code == 200, result.text
    assert sum(bool(row["created_id"]) for row in result.json()) == 1
    rows = client.get(url, headers=admin, params={"office_id": c}).json()["items"]
    assert len(rows) == 1 and rows[0]["start_time"] == source["start_time"]
    assert rows[0]["office_id"] == c and rows[0]["id"] != source["id"]
    assert client.patch(f"{url}/{source['id']}", headers=admin, json={"status":"inactive"}).status_code == 200
    assert client.post(url+"/copy", headers=admin, json=data).status_code == 422


def test_direct_shift_requires_employee_site_and_active_template(client, seed, employee):
    admin = auth_headers(client)
    office = employee["office_id"]
    other = _create_office(client, admin, seed["org"].id)["id"]
    local = _create(client, office, admin)
    foreign = _create(client, other, admin)
    path = f"/api/v1/admin/shifts/assignments/{employee['employee_id']}"
    data = dict(office_id=office, effective_from="2027-01-01", effective_until="2027-01-03")
    for destination in (office, other):
        response = client.post(path, headers=admin, json={**data, "shift_id":foreign["id"], "office_id":destination})
        assert response.status_code == 422, response.text
    result = client.post(path, headers=admin, json={**data, "shift_id":local["id"]})
    assert result.status_code == 201, result.text
    assert result.json()["office_id"] == office
    client.patch(f"/api/v1/admin/shifts/{local['id']}", headers=admin, json={"status":"inactive"})
    later = dict(office_id=office, effective_from="2027-01-04", effective_until="2027-01-06")
    assert client.post(path, headers=admin, json={**later, "shift_id":local["id"]}).status_code == 422


def test_migration_review_preserves_inactive_status(client, seed):
    from datetime import time
    from app.models.entities import Shift, ShiftSiteReview

    org = seed["org"].id
    admin = auth_headers(client)
    site = _create_office(client, admin, org)["id"]
    legacy_id = uuid4()

    async def arrange():
        async with AsyncSession(engine) as db:
            db.add(Shift(id=legacy_id, organization_id=org, name="Legacy", code="OLD",
                         start_time=time(8), end_time=time(16), status="inactive"))
            db.add(ShiftSiteReview(kind="unused", record_id=legacy_id, organization_id=org))
            await db.commit()

    asyncio.run(arrange())
    url = "/api/v1/admin/shifts"
    assert client.get(url, headers=admin).json()["total"] == 0
    params = {"organization_id":str(org)}
    assert client.get(url+"/review", headers=admin, params=params).json()[0]["code"] == "OLD"
    result = client.post(f"{url}/review/{legacy_id}", headers=admin, params={**params,"office_id":site})
    assert result.status_code == 200, result.text
    assert result.json()["office_id"] == site and result.json()["status"] == "inactive"
    assert client.get(url+"/review", headers=admin, params=params).json() == []


def test_bko_inherits_archived_template_and_blocks_site_mismatch(client, seed, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    person = employee["employee_id"]
    org = seed["org"].id
    from tests.test_leave_api import _employee_with_account

    replacement = _employee_with_account(
        client, seed, number="SEC-RELIEF", roles=["employee"], office_id=site
    )["id"]
    shift = _create(client, site, admin)
    other = _create(client, _create_office(client, admin, org)["id"], admin)
    choices = "/api/v1/roster/bko/shifts"
    params = dict(office_id=site, duty_date="2037-01-05")
    response = client.get(choices, headers=admin, params=params)
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [shift["id"]]
    assert response.json()[0]["planned_start"].startswith("2037-01-05T07:00:00")
    assert client.get(choices, headers=employee["headers"], params=params).status_code == 403
    post = client.post("/api/v1/roster/posts", headers=admin, json=dict(
        office_id=site, name="Gerbang", code="G1", service_line="security"))
    assert post.status_code == 201, post.text
    base = dict(office_id=site, post_id=post.json()["id"], duty_date="2037-01-05",
                planned_start="2037-01-05T07:00:00+07:00", planned_end="2037-01-05T15:00:00+07:00")
    path = "/api/v1/roster/assignments"
    for template, expected in ((other,422),(shift,201)):
        result = client.post(path, headers=admin, json=dict(
            **base, employee_id=person, service_line="security", shift_id=template["id"]))
        assert result.status_code == expected, result.text
    assert client.patch(f"/api/v1/admin/shifts/{shift['id']}", headers=admin,
                        json={"status":"archived"}).status_code == 200
    assert client.get(choices, headers=admin, params=params).json() == []
    bko = dict(**base, replacement_employee_id=replacement, reason="Replacement", idempotency_key="site-bko-01")
    path = "/api/v1/roster/bko"
    assert client.post(path, headers=admin, json=dict(**bko, shift_id=shift["id"])).status_code == 422
    bko["replaces_employee_id"] = person
    assert client.post(path, headers=admin, json=dict(**bko, shift_id=other["id"])).status_code == 422
    result = client.post(path, headers=admin, json=bko)
    assert result.status_code == 201, result.text
    assert result.json()["shift_id"] == shift["id"]
