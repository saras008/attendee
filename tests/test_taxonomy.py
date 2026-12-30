from tests.conftest import auth_headers, secondary_headers


def test_create_and_duplicate_department(client, seed):
    headers = auth_headers(client)
    url = f"/api/v1/departments?organization_id={seed['org'].id}"
    response = client.post(url, headers=headers, json={"name": "Engineering", "code": "ENG"})
    assert response.status_code == 201, response.text
    duplicate = client.post(url, headers=headers, json={"name": "Engineering 2", "code": "ENG"})
    assert duplicate.status_code == 409


def test_department_code_scoped_per_organization(client, seed):
    headers = auth_headers(client)
    first = client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    )
    second = client.post(
        f"/api/v1/departments?organization_id={seed['other'].id}", headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    )
    assert first.status_code == 201 and second.status_code == 201


def test_create_position_and_cross_org_denied(client, seed):
    headers = auth_headers(client)
    position = client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Backend Developer", "code": "DEV"},
    )
    assert position.status_code == 201, position.text
    scoped = secondary_headers(client, seed, email="tax.hr@primary.example.com", roles=["hr_admin"])
    other = client.post(
        f"/api/v1/positions?organization_id={seed['other'].id}", headers=headers,
        json={"name": "Consultant", "code": "CON"},
    ).json()
    response = client.get(f"/api/v1/positions/{other['id']}", headers=scoped)
    assert response.status_code == 403


def test_department_cannot_be_deactivated_while_used(client, seed):
    headers = auth_headers(client)
    department = client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    ).json()
    client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "ENG-1", "full_name": "Eng One", "department_id": department["id"]},
    )
    response = client.patch(
        f"/api/v1/departments/{department['id']}/status", headers=headers,
        json={"status": "inactive"},
    )
    assert response.status_code == 409


def test_department_overview_is_superadmin_aggregate(client, seed):
    headers = auth_headers(client)
    organization_id = seed["org"].id
    department = client.post(
        f"/api/v1/departments?organization_id={organization_id}",
        headers=headers,
        json={"name": "Operations", "code": "OPS"},
    ).json()
    assigned = client.post(
        f"/api/v1/employees?organization_id={organization_id}",
        headers=headers,
        json={
            "employee_number": "OPS-1",
            "full_name": "Operations Example",
            "department_id": department["id"],
        },
    )
    unassigned = client.post(
        f"/api/v1/employees?organization_id={organization_id}",
        headers=headers,
        json={"employee_number": "OPS-2", "full_name": "Unassigned Example"},
    )
    assert assigned.status_code == 201, assigned.text
    assert unassigned.status_code == 201, unassigned.text

    response = client.get("/api/v1/departments/overview", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    organization = next(
        row for row in body["organizations"]
        if row["organization_id"] == str(organization_id)
    )
    department_count = next(
        row for row in body["department_employee_counts"]
        if row["department_id"] == department["id"]
    )
    assert organization["departments_total"] >= 1
    assert organization["employees_without_department"] >= 1
    assert department_count["employee_count"] == 1
    assert "Operations Example" not in str(body)

    hr_headers = secondary_headers(
        client, seed, email="department-overview.hr@example.com", roles=["hr_admin"]
    )
    forbidden = client.get("/api/v1/departments/overview", headers=hr_headers)
    assert forbidden.status_code == 403


def test_taxonomy_search_and_sort(client, seed):
    headers = auth_headers(client)
    for code in ("OPS", "FIN", "HRD"):
        client.post(
            f"/api/v1/positions?organization_id={seed['org'].id}", headers=headers,
            json={"name": code, "code": code},
        )
    response = client.get(
        "/api/v1/positions", headers=headers,
        params={"search": "O", "sort_by": "code", "sort_dir": "asc", "page_size": 10},
    )
    assert response.status_code == 200
    codes = [item["code"] for item in response.json()["items"]]
    assert codes == sorted(codes)
    assert "OPS" in codes


def test_position_overview_is_aggregate_and_hr_scoped(client, seed):
    headers = auth_headers(client)
    position = client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}",
        headers=headers,
        json={"name": "Security Guard", "code": "SEC-GUARD"},
    )
    assert position.status_code == 201, position.text
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=headers,
        json={
            "employee_number": "SEC-1",
            "full_name": "Security Example",
            "position_id": position.json()["id"],
        },
    )
    assert employee.status_code == 201, employee.text

    response = client.get("/api/v1/positions/overview", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    organization = next(
        row for row in body["organizations"]
        if row["organization_id"] == str(seed["org"].id)
    )
    position_count = next(
        row for row in body["position_employee_counts"]
        if row["position_id"] == position.json()["id"]
    )
    assert organization["positions_total"] == 1
    assert organization["service_type"] is None
    assert position_count["employee_count"] == 1
    assert "Security Example" not in str(body)

    hr_headers = secondary_headers(
        client, seed, email="position-overview.hr@example.com", roles=["hr_admin"]
    )
    hr_response = client.get("/api/v1/positions/overview", headers=hr_headers)
    assert hr_response.status_code == 200, hr_response.text
    assert [
        row["organization_id"] for row in hr_response.json()["organizations"]
    ] == [str(seed["org"].id)]


def test_position_directory_is_read_only_for_supervisors_and_hidden_from_clients(client, seed):
    admin_headers = auth_headers(client)
    position = client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={"name": "Security Guard", "code": "SEC-GUARD"},
    ).json()

    supervisor_headers = secondary_headers(
        client, seed, email="position-supervisor@example.com", roles=["supervisor"]
    )
    assert client.get("/api/v1/positions", headers=supervisor_headers).status_code == 200
    assert client.get("/api/v1/positions/overview", headers=supervisor_headers).status_code == 403
    assert client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}",
        headers=supervisor_headers,
        json={"name": "Shift Lead", "code": "SHIFT-LEAD"},
    ).status_code == 403

    client_headers = secondary_headers(
        client, seed, email="position-client@example.com", roles=["client_viewer"]
    )
    assert client.get("/api/v1/positions", headers=client_headers).status_code == 403
    assert client.get(
        f"/api/v1/positions/{position['id']}", headers=client_headers
    ).status_code == 403
    permissions = client.get("/api/v1/auth/permissions", headers=client_headers).json()
    assert permissions["permissions"]["positions.read"] is False
    assert permissions["permissions"]["departments.read"] is False


def test_department_directory_matches_position_read_roles(client, seed):
    admin_headers = auth_headers(client)
    department = client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}",
        headers=admin_headers,
        json={"name": "Engineering", "code": "ENG"},
    ).json()

    supervisor_headers = secondary_headers(
        client, seed, email="department-supervisor@example.com", roles=["supervisor"]
    )
    assert client.get("/api/v1/departments", headers=supervisor_headers).status_code == 200
    assert client.get(f"/api/v1/departments/{department['id']}", headers=supervisor_headers).status_code == 200

    for email, role in (
        ("department-client@example.com", "client_viewer"),
        ("department-employee@example.com", "employee"),
    ):
        headers = secondary_headers(client, seed, email=email, roles=[role])
        assert client.get("/api/v1/departments", headers=headers).status_code == 403
        assert client.get(f"/api/v1/departments/{department['id']}", headers=headers).status_code == 403
        assert client.get("/api/v1/positions", headers=headers).status_code == 403


def test_taxonomy_description_can_be_cleared_without_affecting_partial_updates(client, seed):
    headers = auth_headers(client)
    department = client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}",
        headers=headers,
        json={"name": "Engineering", "code": "ENG", "description": "Awal"},
    ).json()
    position = client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}",
        headers=headers,
        json={"name": "Lead", "code": "LEAD", "description": "Awal"},
    ).json()

    partial = client.patch(
        f"/api/v1/departments/{department['id']}", headers=headers,
        json={"name": "Engineering Baru"},
    )
    assert partial.status_code == 200, partial.text
    assert partial.json()["description"] == "Awal"

    cleared = client.patch(
        f"/api/v1/departments/{department['id']}", headers=headers,
        json={"description": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["description"] is None

    position_cleared = client.patch(
        f"/api/v1/positions/{position['id']}", headers=headers,
        json={"description": None},
    )
    assert position_cleared.status_code == 200, position_cleared.text
    assert position_cleared.json()["description"] is None


def test_deactivation_conflict_message_is_indonesian(client, seed):
    headers = auth_headers(client)
    department = client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    ).json()
    position = client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}", headers=headers,
        json={"name": "Guard", "code": "GRD"},
    ).json()
    client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={
            "employee_number": "CONFLICT-1",
            "full_name": "Conflict Example",
            "department_id": department["id"],
            "position_id": position["id"],
        },
    )

    department_response = client.patch(
        f"/api/v1/departments/{department['id']}/status", headers=headers,
        json={"status": "inactive"},
    )
    assert department_response.status_code == 409
    assert "Divisi masih digunakan" in department_response.json()["detail"]

    position_response = client.patch(
        f"/api/v1/positions/{position['id']}/status", headers=headers,
        json={"status": "inactive"},
    )
    assert position_response.status_code == 409
    assert "Jabatan masih digunakan" in position_response.json()["detail"]


def test_global_search_matches_taxonomy_code_and_respects_permission(client, seed):
    admin_headers = auth_headers(client)
    client.post(
        f"/api/v1/departments?organization_id={seed['org'].id}", headers=admin_headers,
        json={"name": "Kebersihan", "code": "CLN-99"},
    )
    client.post(
        f"/api/v1/positions?organization_id={seed['org'].id}", headers=admin_headers,
        json={"name": "Petugas Kebersihan", "code": "CLN-99"},
    )

    admin_results = client.get("/api/v1/search", headers=admin_headers, params={"q": "CLN-99"}).json()["items"]
    types = {item["type"] for item in admin_results}
    assert {"department", "position"}.issubset(types)
    assert any(item["href"] == "/structure?tab=departments" for item in admin_results)
    assert any(item["href"] == "/structure?tab=positions" for item in admin_results)

    client_headers = secondary_headers(
        client, seed, email="search-client@example.com", roles=["client_viewer"]
    )
    client_results = client.get("/api/v1/search", headers=client_headers, params={"q": "CLN-99"}).json()["items"]
    assert not any(item["type"] in {"department", "position"} for item in client_results)
