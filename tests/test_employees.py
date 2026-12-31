from tests.conftest import ADMIN_PASSWORD, auth_headers, secondary_headers


def _office(client, seed, code="HQ"):
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=auth_headers(client),
        json={"name": code, "code": code, "latitude": -6.2, "longitude": 106.8},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_employee_with_office(client, seed):
    office = _office(client, seed)
    headers = auth_headers(client)
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={
            "employee_number": "EMP-001", "full_name": "Jane Doe",
            "email": "jane@primary.example.com", "office_ids": [office["id"]],
            "primary_office_id": office["id"], "hire_date": "2024-01-01",
        },
    )
    assert response.status_code == 201, response.text
    employee_id = response.json()["id"]
    detail = client.get(f"/api/v1/employees/{employee_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["offices"][0]["office_code"] == "HQ"
    assert detail.json()["offices"][0]["is_primary"] is True


def test_duplicate_employee_number(client, seed):
    headers = auth_headers(client)
    url = f"/api/v1/employees?organization_id={seed['org'].id}"
    payload = {"employee_number": "EMP-DUP", "full_name": "Duplicate"}
    assert client.post(url, headers=headers, json=payload).status_code == 201
    response = client.post(url, headers=headers, json=payload)
    assert response.status_code == 409


def test_invalid_email(client, seed):
    headers = auth_headers(client)
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "EMP-BAD", "full_name": "Bad Email", "email": "not-an-email"},
    )
    assert response.status_code == 422


def test_invalid_department_and_position(client, seed):
    headers = auth_headers(client)
    foreign_department = client.post(
        f"/api/v1/departments?organization_id={seed['other'].id}", headers=headers,
        json={"name": "Foreign Dept", "code": "FDEP"},
    ).json()
    foreign_position = client.post(
        f"/api/v1/positions?organization_id={seed['other'].id}", headers=headers,
        json={"name": "Foreign Position", "code": "FPOS"},
    ).json()
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={
            "employee_number": "EMP-X", "full_name": "Cross Org",
            "department_id": foreign_department["id"], "position_id": foreign_position["id"],
        },
    )
    assert response.status_code == 422


def test_employee_pagination_filter_search(client, seed):
    headers = auth_headers(client)
    department = client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    ).json()
    for index, name in enumerate(["Alice One", "Alice Two", "Bob Three"], start=1):
        client.post(
            f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
            json={
                "employee_number": f"EMP-{index:03}", "full_name": name,
                "department_id": department["id"], "email": f"user{index}@primary.example.com",
            },
        )
    response = client.get(
        "/api/v1/employees", headers=headers,
        params={"search": "Alice", "department_id": department["id"], "page": 1, "page_size": 1},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert len(body["items"]) == 1
    assert body["pages"] == 2


def test_employee_soft_delete(client, seed):
    headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "EMP-DEL", "full_name": "Delete Me"},
    ).json()
    response = client.delete(f"/api/v1/employees/{employee['id']}", headers=headers)
    assert response.status_code == 200
    detail = client.get(f"/api/v1/employees/{employee['id']}", headers=headers)
    assert detail.status_code == 404
    listing = client.get("/api/v1/employees", headers=headers, params={"status": "inactive"})
    assert listing.json()["total"] == 0


def test_employee_office_assignment_lifecycle(client, seed):
    office_a = _office(client, seed, "HQ")
    office_b = _office(client, seed, "LAB")
    headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "EMP-OFF", "full_name": "Office User",
              "office_ids": [office_a["id"]], "primary_office_id": office_a["id"]},
    ).json()
    added = client.post(
        f"/api/v1/employees/{employee['id']}/offices", headers=headers,
        json={"office_id": office_b["id"], "is_primary": True},
    )
    assert added.status_code == 201, added.text
    offices = client.get(f"/api/v1/employees/{employee['id']}/offices", headers=headers).json()
    assert len(offices) == 2
    assert sum(1 for item in offices if item["is_primary"]) == 1
    params = {"search": "EMP-OFF", "has_account": False}
    listed = client.get("/api/v1/employees", headers=headers, params=params)
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"][0]["primary_office_name"] == "LAB"
    local = secondary_headers(
        client, seed, email="local.office@primary.example.com", roles=["office_admin"], office_id=office_a["id"],
    )
    scoped = client.get("/api/v1/employees", headers=local, params=params)
    assert scoped.status_code == 200, scoped.text
    assert scoped.json()["items"][0]["id"] == employee["id"]
    assert scoped.json()["items"][0]["primary_office_name"] is None
    for new_primary in (office_a, office_b):
        promoted = client.post(
            f"/api/v1/employees/{employee['id']}/offices", headers=headers,
            json={"office_id": new_primary["id"], "is_primary": True},
        )
        assert promoted.status_code == 201, promoted.text
        offices = client.get(f"/api/v1/employees/{employee['id']}/offices", headers=headers).json()
        assert [row["office_id"] for row in offices if row["is_primary"]] == [new_primary["id"]]
    removed = client.delete(
        f"/api/v1/employees/{employee['id']}/offices/{office_b['id']}", headers=headers
    )
    assert removed.status_code == 200
    offices = client.get(f"/api/v1/employees/{employee['id']}/offices", headers=headers).json()
    assert len(offices) == 1 and offices[0]["is_primary"] is True


def test_cross_organization_employee_access_denied(client, seed):
    headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['other'].id}", headers=headers,
        json={"employee_number": "OTHER-1", "full_name": "Other Person"},
    ).json()
    scoped = secondary_headers(client, seed, email="local.view@primary.example.com", roles=["hr_admin"])
    response = client.get(f"/api/v1/employees/{employee['id']}", headers=scoped)
    assert response.status_code == 403


def test_employee_can_only_read_own_profile(client, seed):
    headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "SELF-1", "full_name": "Self User", "email": "self@primary.example.com"},
    ).json()
    client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=headers,
        json={"email": "self@primary.example.com", "password": "Self-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    self_headers = auth_headers(client, "self@primary.example.com", "Self-Password-123!")
    own = client.get(f"/api/v1/employees/{employee['id']}", headers=self_headers)
    assert own.status_code == 200
    other = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "SELF-2", "full_name": "Other User"},
    ).json()
    denied = client.get(f"/api/v1/employees/{other['id']}", headers=self_headers)
    assert denied.status_code == 403


def test_hr_updates_login_email_independently_of_employee_contact(client, seed, employee):
    headers = employee["headers"]
    employee_url = f"/api/v1/employees/{employee['employee_id']}"
    email_url = f"{employee_url}/account/email"
    hr = secondary_headers(client, seed, email="account-editor@primary.example.com", roles=["hr_admin"])
    original_contact = client.get(employee_url, headers=hr).json()["email"]
    old_email = client.get(f"{employee_url}/account", headers=hr).json()["email"]

    change = {"email": "Updated-Login@primary.example.com"}
    assert client.patch(email_url, headers=headers, json=change).status_code == 403
    assert client.patch(email_url, headers=hr, json={"email": "admin@example.com"}).status_code == 409
    updated = client.patch(email_url, headers=hr, json=change)
    assert updated.status_code == 200, updated.text
    new_email = "updated-login@primary.example.com"
    assert updated.json()["email"] == new_email
    assert client.get(f"{employee_url}/account", headers=hr).json()["email"] == new_email
    assert client.get(employee_url, headers=hr).json()["email"] == original_contact
    assert client.get("/api/v1/auth/me", headers=headers).json()["email"] == new_email

    assert client.post("/api/v1/auth/login", json={"email": old_email, "password": ADMIN_PASSWORD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": new_email, "password": ADMIN_PASSWORD}).status_code == 200


def test_super_admin_roster_hides_private_employee_fields(client, seed):
    headers = auth_headers(client)
    created = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=headers,
        json={
            "employee_number": "OPS-ONLY-1",
            "full_name": "Operational Example",
            "email": "private@example.com",
            "phone": "+620000000001",
            "gender": "female",
            "date_of_birth": "1990-01-01",
            "hire_date": "2024-01-01",
        },
    )
    assert created.status_code == 201, created.text
    employee_id = created.json()["id"]
    account = client.post(
        f"/api/v1/employees/{employee_id}/account",
        headers=headers,
        json={
            "email": "ops-account@example.com",
            "password": "Ops-Account-Password-123!",
            "roles": [{"name": "employee", "organization_id": str(seed["org"].id)}],
        },
    )
    assert account.status_code == 200, account.text

    listed = client.get("/api/v1/employees", headers=headers)
    assert listed.status_code == 200, listed.text
    item = next(row for row in listed.json()["items"] if row["id"] == employee_id)
    assert item["full_name"] == "Operational Example"
    assert item["organization_name"] == "Primary Org"
    assert item["email"] is None
    assert item["phone"] is None
    assert item["gender"] is None
    assert item["date_of_birth"] is None
    assert item["user_id"] is None

    detail = client.get(f"/api/v1/employees/{employee_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["email"] is None
    assert detail.json()["phone"] is None
    assert detail.json()["date_of_birth"] is None


def test_hr_can_read_private_employee_fields_in_own_organization(client, seed):
    admin_headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={
            "employee_number": "HR-PRIVATE-1",
            "full_name": "HR Example",
            "email": "hr-visible@example.com",
            "phone": "+620000000002",
        },
    ).json()
    hr_headers = secondary_headers(
        client, seed, email="hr-reader@primary.example.com", roles=["hr_admin"]
    )

    response = client.get(
        f"/api/v1/employees/{employee['id']}", headers=hr_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["email"] == "hr-visible@example.com"
    assert response.json()["phone"] == "+620000000002"


def test_client_viewer_cannot_read_employee_directory_or_profiles(client, seed):
    office = _office(client, seed, "CLIENT-SCOPE")
    admin_headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={
            "employee_number": "CLIENT-TARGET-1",
            "full_name": "Private Target",
            "office_ids": [office["id"]],
        },
    ).json()
    viewer = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={
            "employee_number": "CLIENT-VIEWER-1",
            "full_name": "Client Viewer",
            "email": "client-viewer@primary.example.com",
            "office_ids": [office["id"]],
        },
    ).json()
    account = client.post(
        f"/api/v1/employees/{viewer['id']}/account",
        headers=admin_headers,
        json={
            "email": "client-viewer@primary.example.com",
            "password": "Client-Viewer-Password-123!",
            "roles": [{
                "name": "client_viewer",
                "organization_id": str(seed["org"].id),
                "office_id": office["id"],
            }],
        },
    )
    assert account.status_code == 200, account.text
    viewer_headers = auth_headers(
        client,
        "client-viewer@primary.example.com",
        "Client-Viewer-Password-123!",
    )

    listing = client.get("/api/v1/employees", headers=viewer_headers)
    profile = client.get(
        f"/api/v1/employees/{employee['id']}", headers=viewer_headers
    )
    permissions = client.get("/api/v1/auth/permissions", headers=viewer_headers)

    assert listing.status_code == 403
    assert profile.status_code == 403
    assert permissions.json()["permissions"]["employees.read"] is False


def test_bujp_admin_lists_only_people_in_assigned_office(client, seed):
    allowed = _office(client, seed, "DANRU-ALLOWED")
    blocked = _office(client, seed, "DANRU-BLOCKED")
    admin_headers = auth_headers(client)
    allowed_employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={
            "employee_number": "DANRU-ALLOWED-1",
            "full_name": "Allowed Person",
            "email": "allowed@example.com",
            "office_ids": [allowed["id"]],
        },
    ).json()
    blocked_employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={
            "employee_number": "DANRU-BLOCKED-1",
            "full_name": "Blocked Person",
            "office_ids": [blocked["id"]],
        },
    ).json()
    danru_headers = secondary_headers(
        client,
        seed,
        email="danru@primary.example.com",
        roles=["bujp_admin"],
        office_id=allowed["id"],
    )

    response = client.get("/api/v1/employees", headers=danru_headers)
    assert response.status_code == 200, response.text
    employee_ids = {row["id"] for row in response.json()["items"]}
    assert allowed_employee["id"] in employee_ids
    assert blocked_employee["id"] not in employee_ids
    allowed_item = next(
        row for row in response.json()["items"] if row["id"] == allowed_employee["id"]
    )
    assert allowed_item["email"] is None


def test_employee_list_filters_by_service_line(client, seed):
    headers = auth_headers(client)
    url = f"/api/v1/employees?organization_id={seed['org'].id}"
    security = client.post(
        url, headers=headers,
        json={"employee_number": "LINE-SEC", "full_name": "Security Line"},
    )
    cleaning = client.post(
        url, headers=headers,
        json={
            "employee_number": "LINE-CLN", "full_name": "Cleaning Line",
            "service_line": "cleaning",
        },
    )
    assert security.status_code == 201, security.text
    assert cleaning.status_code == 201, cleaning.text
    assert security.json()["service_line"] == "security"
    assert cleaning.json()["service_line"] == "cleaning"

    filtered = client.get(
        "/api/v1/employees", headers=headers,
        params={"service_line": "cleaning", "page_size": 100},
    )
    assert filtered.status_code == 200, filtered.text
    numbers = {row["employee_number"] for row in filtered.json()["items"]}
    assert "LINE-CLN" in numbers
    assert "LINE-SEC" not in numbers


def test_employee_overview_is_scoped_for_hr_and_aggregate_for_super_admin(client, seed):
    admin_headers = auth_headers(client)
    for organization, number in ((seed["org"], "OVERVIEW-1"), (seed["other"], "OVERVIEW-2")):
        response = client.post(
            f"/api/v1/employees?organization_id={organization.id}",
            headers=admin_headers,
            json={"employee_number": number, "full_name": number},
        )
        assert response.status_code == 201, response.text

    super_admin_overview = client.get("/api/v1/employees/overview", headers=admin_headers)
    assert super_admin_overview.status_code == 200, super_admin_overview.text
    assert super_admin_overview.json()["total_employees"] == 2
    assert {
        row["organization_id"] for row in super_admin_overview.json()["organizations"]
    } == {str(seed["org"].id), str(seed["other"].id)}

    hr_headers = secondary_headers(
        client, seed, email="hr-overview@primary.example.com", roles=["hr_admin"]
    )
    hr_overview = client.get("/api/v1/employees/overview", headers=hr_headers)
    assert hr_overview.status_code == 200, hr_overview.text
    assert {
        row["organization_id"] for row in hr_overview.json()["organizations"]
    } == {str(seed["org"].id)}
    assert hr_overview.json()["total_employees"] == 2


def test_termination_revokes_all_sessions_and_requires_explicit_reactivation(client, employee):
    from tests.conftest import EMPLOYEE_FIXTURE_EMAIL

    admin = auth_headers(client)
    path = f"/api/v1/employees/{employee['employee_id']}"
    account = client.get(path + "/account", headers=admin).json()
    login = {"email": EMPLOYEE_FIXTURE_EMAIL, "password": ADMIN_PASSWORD}
    second = client.post("/api/v1/auth/login", json=login).json()
    me = "/api/v1/auth/me"
    assert client.get(me, headers=employee["headers"]).status_code == 200
    change = {"status": "inactive", "employment_status": "terminated"}
    assert client.patch(path + "/status", json=change, headers=employee["headers"]).status_code == 403
    assert client.patch(path + "/status", json=change, headers=admin).status_code == 200
    assert client.get(me, headers=employee["headers"]).status_code == 401
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    disabled = client.get(path + "/account", headers=admin).json()
    assert disabled["is_active"] is False
    assert disabled["token_version"] == account["token_version"] + 1
    for url in (path + "/account/status", f"/api/v1/admin/users/{account['user_id']}/status"):
        assert client.patch(url, headers=admin, json={"is_active": True}).status_code == 422
    logs = client.get("/api/v1/audit-logs", headers=admin, params={"action": "account.status_changed"})
    assert any(row["resource_id"] == account["user_id"] and not row["after_data"]["is_active"]
               for row in logs.json()["items"])

    restore = {"status": "active", "employment_status": "active"}
    assert client.patch(path + "/status", json=restore, headers=admin).status_code == 200
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    assert client.patch(path + "/account/status", headers=admin, json={"is_active": True}).status_code == 200
    assert client.get(me, headers=employee["headers"]).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/login", json=login).status_code == 200


def test_profile_termination_revokes_access_but_leave_does_not(client, employee):
    admin = auth_headers(client)
    path = f"/api/v1/employees/{employee['employee_id']}"
    for status, expected in (("on_leave", 200), ("terminated", 401)):
        assert client.patch(path, json={"employment_status": status}, headers=admin).status_code == 200
        assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == expected


def test_employee_soft_delete_revokes_access(client, employee):
    path = f"/api/v1/employees/{employee['employee_id']}"
    assert client.delete(path, headers=auth_headers(client)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401


def test_unauthorized_termination_leaves_employee_and_session_intact(client, seed, employee):
    path = f"/api/v1/employees/{employee['employee_id']}"
    other_hr = secondary_headers(client, seed, email="other-hr@example.com",
                                 roles=["hr_admin"], organization_id=seed["other"].id)
    local = secondary_headers(client, seed, email="site-admin@example.com",
                              roles=["office_admin"], office_id=employee["office_id"])
    for actor in (other_hr, local):
        result = client.patch(path + "/status", headers=actor, json={
            "status": "inactive", "employment_status": "terminated",
        })
        assert result.status_code == 403
    admin = auth_headers(client)
    assert client.get(path, headers=admin).json()["status"] == "active"
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 200
    logs = client.get("/api/v1/audit-logs", headers=admin, params={"action": "account.status_changed"})
    assert logs.json()["total"] == 0


def test_stale_active_account_of_terminated_employee_is_blocked(client, employee):
    import asyncio
    from uuid import UUID

    from sqlalchemy import update

    from app.models.entities import Employee
    from tests.conftest import EMPLOYEE_FIXTURE_EMAIL, engine

    login = {"email": EMPLOYEE_FIXTURE_EMAIL, "password": ADMIN_PASSWORD}
    session = client.post("/api/v1/auth/login", json=login).json()

    async def legacy_termination():
        async with engine.begin() as db:
            await db.execute(update(Employee).where(
                Employee.id == UUID(employee["employee_id"])
            ).values(employment_status="terminated"))

    asyncio.run(legacy_termination())
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]}).status_code == 401
    path = f"/api/v1/employees/{employee['employee_id']}/status"
    assert client.patch(path, headers=auth_headers(client), json={
        "status": "active", "employment_status": "active",
    }).status_code == 200
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401
