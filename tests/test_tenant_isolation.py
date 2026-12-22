import uuid

from tests.conftest import auth_headers, secondary_headers
from app.permissions.context import RoleGrantInfo, TenantContext


def _office(client, seed, code, org_id=None):
    org_id = org_id or seed["org"].id
    response = client.post(
        f"/api/v1/offices?organization_id={org_id}", headers=auth_headers(client),
        json={"name": code, "code": code, "latitude": -6.2, "longitude": 106.8},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _employee(client, seed, number, org_id=None, office_ids=None, manager_id=None):
    org_id = org_id or seed["org"].id
    response = client.post(
        f"/api/v1/employees?organization_id={org_id}", headers=auth_headers(client),
        json={"employee_number": number, "full_name": number, "office_ids": office_ids or [],
              "manager_id": manager_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_office_admin_only_lists_allowed_office_employees(client, seed):
    allowed = _office(client, seed, "ALLOWED")
    blocked = _office(client, seed, "BLOCKED")
    _employee(client, seed, "OA-1", office_ids=[allowed["id"]])
    _employee(client, seed, "OA-2", office_ids=[blocked["id"]])
    headers = secondary_headers(
        client, seed, email="oa@primary.example.com", roles=["office_admin"], office_id=allowed["id"]
    )
    response = client.get("/api/v1/employees", headers=headers)
    assert response.status_code == 200, response.text
    numbers = [item["employee_number"] for item in response.json()["items"]]
    assert numbers == ["OA-1"]


def test_office_admin_cannot_create_employee_in_unscoped_office(client, seed):
    allowed = _office(client, seed, "CREATE-ALLOWED")
    blocked = _office(client, seed, "CREATE-BLOCKED")
    headers = secondary_headers(
        client, seed, email="oa-create@primary.example.com", roles=["office_admin"],
        office_id=allowed["id"],
    )
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "OA-CREATE-1", "full_name": "Out Of Scope",
              "office_ids": [allowed["id"], blocked["id"]]},
    )
    assert response.status_code == 403


def test_office_admin_cannot_assign_unscoped_office(client, seed):
    allowed = _office(client, seed, "ASSIGN-ALLOWED")
    blocked = _office(client, seed, "ASSIGN-BLOCKED")
    employee = _employee(client, seed, "OA-ASSIGN-1", office_ids=[allowed["id"]])
    headers = secondary_headers(
        client, seed, email="oa-assign@primary.example.com", roles=["office_admin"],
        office_id=allowed["id"],
    )
    response = client.post(
        f"/api/v1/employees/{employee['id']}/offices", headers=headers,
        json={"office_id": blocked["id"], "is_primary": False},
    )
    assert response.status_code == 403


def test_hr_admin_cannot_grant_role_in_unmanaged_organization(client, seed):
    employee = _employee(client, seed, "CROSS-GRANT-1")
    headers = secondary_headers(
        client, seed, email="hr-grant@primary.example.com", roles=["hr_admin"]
    )
    response = client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=headers,
        json={"email": "cross-grant@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee", "organization_id": str(seed["other"].id)}]},
    )
    assert response.status_code == 403


def _grant_supervisor(client, seed, manager, email):
    response = client.post(
        f"/api/v1/employees/{manager['id']}/account", headers=auth_headers(client),
        json={"email": email, "password": "Strong-Password-123!",
              "roles": [{"name": "supervisor", "organization_id": str(seed["org"].id)}]},
    )
    assert response.status_code in (200, 201), response.text


def test_supervisor_only_sees_direct_reports(client, seed):
    manager = _employee(client, seed, "MGR-1")
    _grant_supervisor(client, seed, manager, "supervisor@primary.example.com")
    report = _employee(client, seed, "REP-1", manager_id=manager["id"])
    _employee(client, seed, "REP-2")
    headers = auth_headers(client, "supervisor@primary.example.com", "Strong-Password-123!")
    response = client.get("/api/v1/employees", headers=headers)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [report["id"]]


def test_manager_without_supervisor_role_is_rejected(client, seed):
    manager = _employee(client, seed, "MGR-NOROLE")
    response = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=auth_headers(client),
        json={"employee_number": "REP-NOROLE", "full_name": "REP-NOROLE", "office_ids": [],
              "manager_id": manager["id"]},
    )
    assert response.status_code == 422


def test_hr_admin_cannot_create_employee_in_other_organization(client, seed):
    headers = secondary_headers(client, seed, email="hr.tenant@primary.example.com", roles=["hr_admin"])
    response = client.post(
        f"/api/v1/employees?organization_id={seed['other'].id}", headers=headers,
        json={"employee_number": "CROSS-1", "full_name": "Cross Org"},
    )
    assert response.status_code == 403


def test_cross_org_office_removal_denied(client, seed):
    own_office = _office(client, seed, "OWN")
    other_employee = _employee(client, seed, "OTHER-EMP", org_id=seed["other"].id)
    headers = secondary_headers(
        client, seed, email="oa2@primary.example.com", roles=["office_admin"], office_id=own_office["id"]
    )
    response = client.delete(
        f"/api/v1/employees/{other_employee['id']}/offices/{own_office['id']}", headers=headers
    )
    assert response.status_code == 403


def test_employee_cannot_update_profile(client, seed):
    employee = _employee(client, seed, "SELF-EDIT", manager_id=None)
    client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=auth_headers(client),
        json={"email": "selfedit@primary.example.com", "password": "Strong-Password-123!",
              "roles": [{"name": "employee"}]},
    )
    headers = auth_headers(client, "selfedit@primary.example.com", "Strong-Password-123!")
    response = client.patch(
        f"/api/v1/employees/{employee['id']}", headers=headers, json={"full_name": "Changed"}
    )
    assert response.status_code == 403


def test_command_admin_uses_explicit_office_grant_for_scope(seed):
    allowed_office = uuid.uuid4()
    other_office = uuid.uuid4()
    ctx = TenantContext(
        user=seed["admin"],
        roles={"bujp_admin"},
        grants=[
            RoleGrantInfo(
                name="bujp_admin",
                organization_id=seed["org"].id,
                office_id=allowed_office,
            )
        ],
    )

    assert ctx.can_access_office(seed["org"].id, allowed_office)
    assert not ctx.can_access_office(seed["org"].id, other_office)
