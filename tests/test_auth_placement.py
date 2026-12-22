from tests.conftest import OFFICE_FIXTURE_PAYLOAD, auth_headers


def _office(client, seed, name, code):
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=auth_headers(client),
        json={**OFFICE_FIXTURE_PAYLOAD, "name": name, "code": code},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_me_site_name_uses_primary_office_for_multi_office_employee(client, seed):
    first = _office(client, seed, "Pos Utama", "PLC-1")
    second = _office(client, seed, "Pos Cabang", "PLC-2")
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=auth_headers(client),
        json={
            "employee_number": "PLC-EMP", "full_name": "Placed Employee",
            "email": "placed@primary.example.com",
            "office_ids": [first, second], "primary_office_id": second,
        },
    )
    assert employee.status_code == 201, employee.text
    account = client.post(
        f"/api/v1/employees/{employee.json()['id']}/account", headers=auth_headers(client),
        json={
            "email": "placed@primary.example.com", "password": "Strong-Password-123!",
            "roles": [{"name": "employee", "organization_id": str(seed["org"].id)}],
        },
    )
    assert account.status_code == 200, account.text

    me = client.get(
        "/api/v1/auth/permissions", headers=auth_headers(client, "placed@primary.example.com", "Strong-Password-123!"),
    )
    assert me.status_code == 200, me.text
    assert me.json()["site_name"] == "Pos Cabang"
