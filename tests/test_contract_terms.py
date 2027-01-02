from datetime import date

from app.site_clients import terms
from tests.conftest import auth_headers, secondary_headers
from tests.test_client_portal import _office


def test_amendment_keeps_identity_and_past_terms(client, seed, monkeypatch):
    monkeypatch.setattr(terms, "today", lambda _site: date(2030, 3, 15))
    staff = auth_headers(client)
    hr = secondary_headers(client, seed, email="hr69@example.com", roles=["hr_admin"])
    peer = secondary_headers(client, seed, email="peer69@example.com", roles=["super_admin"])
    site = _office(client, seed, "TERM69")["id"]
    viewer = secondary_headers(
        client, seed, email="pic69@example.com", roles=["client_viewer"], office_id=site
    )
    path = "/api/v1/client-portal/admin/customers"
    config = {
        "user_ids": [],
        "contracts": [
            {
                "start_date": "2030-01-01",
                "end_date": "2030-12-31",
                "office_id": site,
                "service_line": "security",
                "contract_reference": "SPK-1",
            }
        ],
    }
    response = client.post(
        path, headers=staff, json={"name": "Synthetic", "code": "SYN69", **config}
    )
    assert response.status_code == 201, response.text
    key = response.json()["contracts"][0]["id"]
    replace = path + "/" + response.json()["id"] + "/configuration"
    url = "/api/v1/contract-terms/"
    assert client.get(url + site, headers=viewer).status_code == 403

    def at(day, actor=hr):
        result = client.get(url + site, params={"day": day}, headers=actor)
        assert result.status_code == 200, result.text
        return result.json()[0]

    assert at("2029-12-31")["state"] == "scheduled"
    assert at("2030-12-31")["state"] == "active"
    assert at("2031-01-01")["state"] == "ended"
    body = {
        "version": 0,
        "effective": "2030-01-01",
        "parent": "IND-1",
        "title": "Jaga",
        "minimum": 20,
        "competencies": "K3",
        "hours": "24 jam",
        "pattern": "3 sif",
        "sla": "S1",
        "standard": "ISO",
        "provider_pic": "P1",
        "client_pic": "P2",
        "document": "DOC-1",
        "sharing": "none",
        "reason": "awal",
    }
    commercial = {"amount_idr": 12345000, "billing_method": "monthly"}
    assert client.post(url + key, headers=hr, json=body | commercial).status_code == 403
    result = client.post(url + key, headers=staff, json=body | commercial | {"draft": True})
    assert result.status_code == 201, result.text

    def decide(result, actor, action="approve"):
        return client.post(
            url + key + "/" + result.json()["id"],
            headers=actor,
            json={"action": action, "note": "verified"},
        )

    assert decide(result, staff, "submit").status_code == 200
    assert decide(result, staff).status_code == 403
    assert decide(result, hr).status_code == 403
    assert decide(result, peer).status_code == 200
    assert decide(result, peer).status_code == 409
    second = body | {"version": 1, "effective": "2030-04-01", "minimum": 25, "document": "DOC-2"}
    result = client.post(url + key, headers=hr, json=second)
    assert result.status_code == 201, result.text
    assert at("2030-04-01")["effective_version"] == 1
    assert decide(result, staff).status_code == 200
    march = at("2030-03-31")
    april = at("2030-04-01")
    assert march["id"] == april["id"] == key
    assert march["effective_version"] == 1 and march["versions"][1]["details"]["minimum"] == 20
    assert april["effective_version"] == 2 and april["versions"][0]["details"]["minimum"] == 25
    assert "amount_idr" not in str(april) and "monthly" not in str(april)
    assert at("2030-04-01", staff)["versions"][0]["details"]["amount_idr"] == 12345000
    third = body | {"version": 2, "effective": "2030-04-15", "minimum": 28}
    result = client.post(url + key, headers=hr, json=third)
    assert decide(result, staff).status_code == 200
    assert at("2030-04-14")["effective_version"] == 2 and at("2030-04-15")["effective_version"] == 3
    assert client.put(replace, headers=staff, json=config).json()["contracts"][0]["id"] == key
    assert (
        client.put(replace, headers=staff, json={"contracts": [], "user_ids": []}).status_code
        == 409
    )
    result = client.post(
        url + key,
        headers=hr,
        json=body | {"version": 3, "effective": "2030-03-15", "operation": "suspend"},
    )
    assert decide(result, staff).status_code == 200
    assert at("2030-03-15")["state"] == "suspend"
    assert (
        client.patch(
            "/api/v1/site-clients/" + site, headers=staff, json={"contract_active": True}
        ).status_code
        == 409
    )
