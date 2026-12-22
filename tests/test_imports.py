from tests.conftest import ADMIN_PASSWORD, auth_headers, secondary_headers

HEADER = (
    "employee_number,full_name,email,phone,gender,date_of_birth,hire_date,"
    "employment_type,employment_status,department_code,position_code,office_codes\n"
)


def _seed_codes(client, seed):
    headers = auth_headers(client)
    client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    )
    client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Developer", "code": "DEV"},
    )
    office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers,
        json={"name": "HQ", "code": "HQ", "latitude": -6.2, "longitude": 106.8},
    ).json()
    return office["id"]


def _upload(client, seed, content, *, path="", data=None):
    return client.post(
        f"/api/v1/employees/import{path}?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        files={"file": ("employees.csv", content.encode(), "text/csv")},
        data=data or {},
    )


def test_valid_csv_import(client, seed):
    _seed_codes(client, seed)
    content = HEADER + (
        "IMP-001,Imported One,imp1@primary.example.com,+6221001,female,1990-01-01,2024-01-01,"
        "full_time,active,ENG,DEV,HQ\n"
    )
    response = _upload(client, seed, content)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] == 1 and body["invalid_rows"] == 0
    listing = client.get("/api/v1/employees", headers=auth_headers(client))
    assert listing.json()["total"] == 1


def test_invalid_csv_header(client, seed):
    response = _upload(client, seed, "employee_number,full_name\nEMP-1,Bad\n")
    assert response.status_code == 422


def test_duplicate_employees_in_csv(client, seed):
    row = "DUP-1,Duplicate Person,dup@primary.example.com,,,,,full_time,active,,\n"
    response = _upload(client, seed, HEADER + row + row, path="/validate")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["invalid_rows"] == 1
    assert any("duplicate employee number" in error["message"] for error in body["errors"])


def test_dry_run_does_not_import(client, seed):
    _seed_codes(client, seed)
    content = HEADER + "DRY-1,Dry Run,dry@primary.example.com,,,,full_time,active,ENG,DEV,HQ\n"
    response = _upload(client, seed, content, data={"dry_run": "true"})
    assert response.status_code == 200
    assert response.json()["dry_run"] is True
    assert response.json()["created"] == 0
    listing = client.get("/api/v1/employees", headers=auth_headers(client))
    assert listing.json()["total"] == 0


def test_atomic_import_rolls_back_all_rows(client, seed):
    _seed_codes(client, seed)
    content = HEADER + (
        "ATOM-1,Valid Person,atom1@primary.example.com,,,,,full_time,active,ENG,DEV,HQ\n"
        "ATOM-2,Bad Person,bad-email,,,,,full_time,active,ENG,DEV,HQ\n"
    )
    response = _upload(client, seed, content)
    assert response.status_code == 200
    assert response.json()["created"] == 0
    assert response.json()["invalid_rows"] == 1
    listing = client.get("/api/v1/employees", headers=auth_headers(client))
    assert listing.json()["total"] == 0


def test_partial_import_when_atomic_disabled(client, seed):
    _seed_codes(client, seed)
    content = HEADER + (
        "PART-1,Valid Person,part1@primary.example.com,,,,,full_time,active,ENG,DEV,HQ\n"
        "PART-2,Bad Person,bad-email,,,,,full_time,active,ENG,DEV,HQ\n"
    )
    response = _upload(client, seed, content, data={"atomic": "false"})
    assert response.status_code == 200, response.text
    assert response.json()["created"] == 1
    listing = client.get("/api/v1/employees", headers=auth_headers(client))
    assert listing.json()["total"] == 1


def test_template_is_formula_safe(client, seed):
    response = client.get("/api/v1/employees/import/template", headers=auth_headers(client))
    assert response.status_code == 200
    assert "employee_number,full_name,email" in response.text
    assert "=CMD" not in response.text


def test_import_requires_permission(client, seed):
    headers = secondary_headers(client, seed, email="viewer@primary.example.com", roles=["auditor"])
    response = client.post(
        f"/api/v1/employees/import/validate?organization_id={seed['org'].id}",
        headers=headers,
        files={"file": ("employees.csv", (HEADER).encode(), "text/csv")},
    )
    assert response.status_code == 403


def test_hr_validates_and_imports_cleaning_profile_in_own_organization(client, seed):
    _seed_codes(client, seed)
    hr = secondary_headers(client, seed, email="import-hr@primary.example.com", roles=["hr_admin"])
    url = "/api/v1/employees/import"
    header = HEADER.rstrip("\n") + ",service_line\n"
    row = "BULK-CLN,Imported Cleaner,testcleaner@primary.example.com,,,,,full_time,active,ENG,DEV,HQ|HQ,"
    org_id = seed["org"].id

    def upload(path, service, target=org_id):
        return client.post(
            f"{url}{path}", params={"organization_id": target}, headers=hr,
            files={"file": ("employees.csv", (header + row + service + "\n").encode(), "text/csv")},
        )

    assert upload("/validate", "cleaning", seed["other"].id).status_code == 403
    invalid = upload("/validate", "other")
    assert invalid.status_code == 200, invalid.text
    assert invalid.json()["errors"][0]["field"] == "service_line"
    validated = upload("/validate", "cleaning")
    assert validated.status_code == 200, validated.text
    assert validated.json()["created"] == 0
    assert validated.json()["preview"][0]["service_line"] == "cleaning"

    imported = upload("", "cleaning")
    assert imported.status_code == 200, imported.text
    assert imported.json()["created"] == 1
    worker_id = imported.json()["imported_ids"][0]
    assert client.get(f"/api/v1/employees/{worker_id}", headers=hr).json()["service_line"] == "cleaning"
    assert len(client.get(f"/api/v1/employees/{worker_id}/offices", headers=hr).json()) == 1
    repeated = upload("", "cleaning")
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["created"] == 0
    assert repeated.json()["invalid_rows"] == 1

    account = client.post(f"/api/v1/employees/{worker_id}/account", headers=hr, json={
        "email": "testcleaner@primary.example.com", "password": ADMIN_PASSWORD,
        "roles": [{"name": "employee"}],
    })
    assert account.status_code == 200, account.text
    employee = auth_headers(client, "testcleaner@primary.example.com")
    permissions = client.get("/api/v1/auth/permissions", headers=employee)
    assert permissions.status_code == 200, permissions.text
    assert permissions.json()["service_type"] == "cleaning"
