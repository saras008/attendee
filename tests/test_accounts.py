from tests.conftest import auth_headers, secondary_headers


def _employee(client, seed, number="ACC-1", email="acc@primary.example.com"):
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=auth_headers(client),
        json={"employee_number": number, "full_name": f"Account User {number}", "email": email},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_employee_account(client, seed):
    employee = _employee(client, seed)
    response = client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=auth_headers(client),
        json={"email": "acc@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["email"] == "acc@primary.example.com"
    assert body["roles"][0]["name"] == "employee"
    user_headers = auth_headers(client, "acc@primary.example.com", "Strong-Password-123!")
    assert client.get("/api/v1/auth/me", headers=user_headers).status_code == 200


def test_hr_bulk_creates_accounts_with_scoped_roles_and_one_time_passwords(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="bulk-hr@primary.example.com", roles=["hr_admin"])
    office = client.post(f"/api/v1/offices?organization_id={seed['org'].id}", headers=admin, json={
        "name": "Bulk Office", "code": "BULK-OFFICE", "latitude": -6.2, "longitude": 106.8,
    })
    assert office.status_code == 201, office.text
    office_id = office.json()["id"]
    employee = _employee(client, seed, "BULK-1", "bulk-1@primary.example.com")
    leader = _employee(client, seed, "BULK-2", "bulk-2@primary.example.com")
    invalid = _employee(client, seed, "BULK-3", "bulk-3@primary.example.com")
    assigned = client.post(f"/api/v1/employees/{leader['id']}/offices", headers=admin, json={"office_id": office_id})
    assert assigned.status_code == 201, assigned.text
    url = "/api/v1/employees/accounts/bulk"
    payload = {
        "organization_id": str(seed["org"].id),
        "employees": [
            {"employee_id": employee["id"]},
            {"employee_id": leader["id"], "role": "squad_leader", "office_id": office_id},
            {"employee_id": invalid["id"], "role": "korlap", "office_id": office_id},
        ],
    }
    assert client.post(url, headers=hr, json={**payload, "organization_id": str(seed["other"].id)}).status_code == 403
    preview = client.post(url, headers=hr, json=payload)
    assert preview.status_code == 200, preview.text
    rows = {row["employee_id"]: row for row in preview.json()}
    assert rows[employee["id"]]["status"] == rows[leader["id"]]["status"] == "ready"
    assert rows[invalid["id"]]["status"] == "failed"
    assert all("initial_password" not in row for row in rows.values())
    assert client.get(f"/api/v1/employees/{employee['id']}", headers=hr).json()["user_id"] is None

    committed = client.post(url, headers=hr, json={**payload, "dry_run": False})
    assert committed.status_code == 200, committed.text
    assert set(committed.headers["cache-control"].split(", ")) == {"private", "no-store"}
    rows = {row["employee_id"]: row for row in committed.json()}
    assert rows[employee["id"]]["status"] == rows[leader["id"]]["status"] == "created"
    assert rows[invalid["id"]]["status"] == "failed"
    assert rows[employee["id"]]["initial_password"] != rows[leader["id"]]["initial_password"]
    login = auth_headers(client, rows[leader["id"]]["email"], rows[leader["id"]]["initial_password"])
    permissions = client.get("/api/v1/auth/permissions", headers=login).json()
    assert permissions["roles"] == ["employee", "squad_leader"]
    assert permissions["office_ids"] == [office_id]
    repeated = client.post(url, headers=hr, json={**payload, "dry_run": False}).json()
    assert {row["status"] for row in repeated} == {"skipped", "failed"}
    assert all("initial_password" not in row for row in repeated)


def test_list_employees_filters_by_account_link(client, seed):
    linked = _employee(client, seed, "ACC-HAS-1", "acc-has-1@primary.example.com")
    unlinked = _employee(client, seed, "ACC-HAS-2", "acc-has-2@primary.example.com")
    created = client.post(
        f"/api/v1/employees/{linked['id']}/account", headers=auth_headers(client),
        json={"email": "acc-has-1@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    assert created.status_code == 200, created.text
    url = f"/api/v1/employees?organization_id={seed['org'].id}"
    headers = auth_headers(client)

    without = client.get(f"{url}&has_account=false&search=Account User", headers=headers).json()
    with_account = client.get(f"{url}&has_account=true&search=Account User", headers=headers).json()

    assert [item["id"] for item in without["items"]] == [unlinked["id"]]
    assert [item["id"] for item in with_account["items"]] == [linked["id"]]


def test_duplicate_account_link_and_email(client, seed):
    employee = _employee(client, seed, "ACC-2", "acc2@primary.example.com")
    payload = {"email": "acc2@primary.example.com", "password": "Strong-Password-123!"}
    url = f"/api/v1/employees/{employee['id']}/account"
    assert client.post(url, headers=auth_headers(client), json=payload).status_code == 200
    assert client.post(url, headers=auth_headers(client), json=payload).status_code == 409

    other = _employee(client, seed, "ACC-3", "acc3@primary.example.com")
    duplicate_email = client.post(
        f"/api/v1/employees/{other['id']}/account", headers=auth_headers(client), json=payload
    )
    assert duplicate_email.status_code == 409


def test_role_assignment_requires_authorization(client, seed):
    hr_headers = secondary_headers(client, seed, email="hr.roles@primary.example.com", roles=["hr_admin"])
    employee = _employee(client, seed, "ACC-4", "acc4@primary.example.com")
    response = client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=hr_headers,
        json={"email": "acc4@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "super_admin"}]},
    )
    assert response.status_code == 403


def test_disabled_account_cannot_authenticate(client, seed):
    employee = _employee(client, seed, "ACC-5", "acc5@primary.example.com")
    client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=auth_headers(client),
        json={"email": "acc5@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    response = client.patch(
        f"/api/v1/employees/{employee['id']}/account/status", headers=auth_headers(client),
        json={"is_active": False},
    )
    assert response.status_code == 200
    assert client.post(
        "/api/v1/auth/login", json={"email": "acc5@primary.example.com", "password": "Strong-Password-123!"}
    ).status_code == 401


def test_reset_password_invalidates_access_token(client, seed):
    employee = _employee(client, seed, "ACC-6", "acc6@primary.example.com")
    client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=auth_headers(client),
        json={"email": "acc6@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    old_headers = auth_headers(client, "acc6@primary.example.com", "Strong-Password-123!")
    reset = client.post(
        f"/api/v1/employees/{employee['id']}/account/reset-password", headers=auth_headers(client),
        json={"new_password": "Brand-New-Password-123!"},
    )
    assert reset.status_code == 200, reset.text
    assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 401
    assert auth_headers(client, "acc6@primary.example.com", "Brand-New-Password-123!")


def test_weak_password_rejected(client, seed):
    employee = _employee(client, seed, "ACC-7", "acc7@primary.example.com")
    response = client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=auth_headers(client),
        json={"email": "acc7@primary.example.com", "password": "weak"},
    )
    assert response.status_code == 422


def test_roles_can_be_replaced(client, seed):
    employee = _employee(client, seed, "ACC-8", "acc8@primary.example.com")
    client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=auth_headers(client),
        json={"email": "acc8@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    response = client.patch(
        f"/api/v1/employees/{employee['id']}/account/roles", headers=auth_headers(client),
        json=[{"name": "auditor", "organization_id": str(seed["org"].id)}],
    )
    assert response.status_code == 200, response.text
    assert [role["name"] for role in response.json()["roles"]] == ["auditor"]


def test_hr_cannot_manage_global_admin(client, seed):
    hr = secondary_headers(client, seed, email="hr-admin@example.com", roles=["hr_admin"])
    path = "/api/v1/admin/users"
    target = f"{path}/{seed['admin'].id}"
    payload = {"email": "admin2@example.com", "full_name": "Test", "password": seed["admin_password"],
               "organization_id": str(seed["org"].id), "roles": [{"name": "super_admin"}]}
    assert client.post(path, headers=hr, json=payload).status_code == 403
    assert client.patch(target + "/email", headers=hr, json={"email": payload["email"]}).status_code == 403
    assert client.patch(target + "/status", headers=hr, json={"is_active": False}).status_code == 403
    assert client.post(target + "/reset-password", headers=hr, json={"new_password": payload["password"]}).status_code == 403
    assert client.get(target + "/device", headers=hr).status_code == 403
    assert client.delete(target, headers=hr).status_code == 403
    payload["roles"] = [{"name": "hr_admin"}]
    assert client.post(path, headers=auth_headers(client), json=payload).status_code == 422
