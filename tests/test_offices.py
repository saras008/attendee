from tests.conftest import auth_headers, secondary_headers


OFFICE_PAYLOAD = {
    "name": "Head Office", "code": "HQ", "address": "Jl. Sudirman",
    "latitude": -6.2, "longitude": 106.8, "geofence_radius": 120,
}


def test_create_office(client, seed):
    headers = auth_headers(client)
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers, json=OFFICE_PAYLOAD
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["code"] == "HQ"
    assert body["geofence_radius"] == 120
    assert body["organization_id"] == str(seed["org"].id)


def test_invalid_coordinates_and_radius(client, seed):
    headers = auth_headers(client)
    bad_lat = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers,
        json={**OFFICE_PAYLOAD, "code": "BADLAT", "latitude": 100},
    )
    assert bad_lat.status_code == 422
    bad_radius = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers,
        json={**OFFICE_PAYLOAD, "code": "BADRAD", "geofence_radius": 0},
    )
    assert bad_radius.status_code == 422


def test_duplicate_office_code_within_organization(client, seed):
    headers = auth_headers(client)
    url = f"/api/v1/offices?organization_id={seed['org'].id}"
    assert client.post(url, headers=headers, json=OFFICE_PAYLOAD).status_code == 201
    response = client.post(url, headers=headers, json={**OFFICE_PAYLOAD, "name": "Other"})
    assert response.status_code == 409


def test_same_code_allowed_in_other_organization(client, seed):
    headers = auth_headers(client)
    assert client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers, json=OFFICE_PAYLOAD
    ).status_code == 201
    response = client.post(
        f"/api/v1/offices?organization_id={seed['other'].id}", headers=headers, json=OFFICE_PAYLOAD
    )
    assert response.status_code == 201


def test_cross_organization_office_access_denied(client, seed):
    headers = auth_headers(client)
    created = client.post(
        f"/api/v1/offices?organization_id={seed['other'].id}", headers=headers, json=OFFICE_PAYLOAD
    )
    other_office_id = created.json()["id"]
    scoped = secondary_headers(client, seed, email="local.hr@primary.example.com", roles=["hr_admin"])
    response = client.get(f"/api/v1/offices/{other_office_id}", headers=scoped)
    assert response.status_code == 403


def test_office_admin_can_update_assigned_office_only(client, seed):
    headers = auth_headers(client)
    office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers, json=OFFICE_PAYLOAD
    ).json()
    other_office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers,
        json={**OFFICE_PAYLOAD, "code": "BRANCH"},
    ).json()
    scoped = secondary_headers(
        client, seed, email="office.admin@primary.example.com",
        roles=["office_admin"], office_id=office["id"],
    )
    allowed = client.patch(
        f"/api/v1/offices/{office['id']}", headers=scoped, json={"name": "Renamed HQ"}
    )
    assert allowed.status_code == 200, allowed.text
    denied = client.patch(
        f"/api/v1/offices/{other_office['id']}", headers=scoped, json={"name": "Nope"}
    )
    assert denied.status_code == 403


def test_office_status_and_listing(client, seed):
    headers = auth_headers(client)
    client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers, json=OFFICE_PAYLOAD
    )
    response = client.get(
        "/api/v1/offices", headers=headers,
        params={"search": "HQ", "status": "active", "page_size": 1},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    office_id = response.json()["items"][0]["id"]
    status_response = client.patch(
        f"/api/v1/offices/{office_id}/status", headers=headers, json={"status": "inactive"}
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "inactive"


def test_office_pages_do_not_overlap_for_equal_status(client, seed):
    headers = auth_headers(client)
    url = "/api/v1/offices"
    for code in ("HQ1", "HQ2"):
        created = client.post(url, params={"organization_id": str(seed["org"].id)},
                              headers=headers, json={**OFFICE_PAYLOAD, "name": code, "code": code})
        assert created.status_code == 201, created.text
    ids = [
        client.get(url, headers=headers, params={"page": page, "page_size": 1, "sort_by": "status",
                                                "search": "HQ"}).json()["items"][0]["id"]
        for page in (1, 2)
    ]
    assert len(set(ids)) == 2
