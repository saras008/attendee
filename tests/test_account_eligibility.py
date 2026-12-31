from tests.conftest import ADMIN_PASSWORD, auth_headers, secondary_headers
from tests.test_auth_placement import _office


def test_individual_and_bulk_share_scope_and_recheck_at_commit(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="accounts@primary.example.com", roles=["hr_admin"])
    other = secondary_headers(
        client,
        seed,
        email="foreign@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    org = str(seed["org"].id)
    site = _office(client, seed, "Utama", "UT")
    second = _office(client, seed, "Tambahan", "TM")
    base = "/api/v1/employees"
    email = "test20@primary.example.com"
    person = client.post(
        base,
        headers=admin,
        params={"organization_id": org},
        json={
            "employee_number": "EMP20",
            "full_name": "Personel Dua Puluh",
            "email": email,
            "office_ids": [site],
        },
    ).json()
    path = base + "/" + person["id"]

    def single(office, headers=hr):
        return client.post(
            path + "/account",
            headers=headers,
            json={
                "email": email,
                "password": ADMIN_PASSWORD,
                "roles": [{"name": "korlap", "office_id": office}],
            },
        ).status_code

    def bulk(office, preview=True):
        return client.post(
            base + "/accounts/bulk",
            headers=hr,
            json={
                "organization_id": org,
                "dry_run": preview,
                "employees": [{"employee_id": person["id"], "role": "korlap", "office_id": office}],
            },
        ).json()[0]["status"]

    def portal(office):
        return client.post(
            "/api/v1/admin/users",
            headers=admin,
            json={
                "organization_id": org,
                "employee_id": person["id"],
                "email": email,
                "full_name": "Personel Dua Puluh",
                "password": ADMIN_PASSWORD,
                "roles": [{"name": "korlap", "office_id": office}],
            },
        )

    assert single(site, other) == 403
    assert portal(second).status_code == 422
    assert single(second) == 422 and bulk(second) == "failed"
    assert single(None) == 422 and bulk(None) == "failed"
    assert bulk(site) == "ready"
    office_url = "/api/v1/offices/" + site + "/status"
    assert client.patch(office_url, headers=admin, json={"status": "inactive"}).status_code == 200
    assert single(site) == 422 and bulk(site, False) == "failed"
    assert portal(site).status_code == 422
    assert client.patch(office_url, headers=admin, json={"status": "active"}).status_code == 200
    assert (
        client.patch(path, headers=admin, json={"employment_status": "terminated"}).status_code
        == 200
    )
    assert single(site) == 422 and bulk(site, False) == "failed"
    assert portal(site).status_code == 422
    assert (
        client.patch(path, headers=admin, json={"employment_status": "active"}).status_code == 200
    )
    assert bulk(site, False) == "created" and bulk(site, False) == "skipped"
    assert single(site) == 409
