from tests.conftest import auth_headers


def test_employee_reads_own_profile(client, seed, employee):
    response = client.get("/api/v1/employees/me", headers=employee["headers"])
    assert response.status_code == 200, response.text
    assert response.json()["id"] == str(employee["employee_id"])


def test_admin_without_employee_account_cannot_use_self_routes(client, seed):
    headers = auth_headers(client)
    assert client.get("/api/v1/employees/me", headers=headers).status_code == 403


def test_self_routes_require_authentication(client, seed):
    assert client.get("/api/v1/employees/me").status_code == 401
    assert client.get("/api/v1/employees/me/policy/effective").status_code == 401


def test_employee_without_shift_or_schedule_gets_not_found(client, seed, employee):
    headers = employee["headers"]
    assert client.get("/api/v1/employees/me/schedule/current", headers=headers).status_code == 404
    assert client.get("/api/v1/employees/me/shift/current", headers=headers).status_code == 404


def test_employee_reads_effective_attendance_policy(client, seed, employee):
    response = client.get("/api/v1/employees/me/policy/effective", headers=employee["headers"])
    assert response.status_code == 200, response.text
    assert response.json()["organization_id"] == str(seed["org"].id)
