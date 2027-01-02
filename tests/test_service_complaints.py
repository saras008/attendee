from uuid import uuid4

from app.core.config import get_settings
from tests.conftest import auth_headers, secondary_headers
from tests.test_client_portal import _client_account, _office

ROOT = "/api/v1/service-complaints"


def test_history_is_scoped_and_verification_independent(client, seed, monkeypatch):
    staff = auth_headers(client)
    hr = secondary_headers(client, seed, email="verify77@example.com", roles=["hr_admin"])
    office = _office(client, seed, "CASE77")
    customer, user = _client_account(client, seed, office, "customer77@example.com")
    peer, other = _client_account(client, seed, office, "other77@example.com")
    for line, member in (("cleaning", user), ("security", other)):
        created = client.post(
            "/api/v1/client-portal/admin/customers",
            headers=staff,
            json={
                "name": "Client " + line,
                "code": "T77" + line.upper(),
                "user_ids": [member],
                "contracts": [
                    {"office_id": office["id"], "service_line": line, "start_date": "2024-01-01"}
                ],
            },
        )
        assert created.status_code == 201, created.text
        if line == "cleaning":
            configuration = (
                "/api/v1/client-portal/admin/customers/" + created.json()["id"] + "/configuration"
            )
    listing = client.get(ROOT, headers=customer)
    assert listing.status_code == 200, listing.text
    contract = next(iter(listing.json()["contracts"]))
    data = {
        "contract_id": contract,
        "incident": "IR-77",
        "category": "quality",
        "priority": "high",
        "note": "Internal-only",
    }
    assert client.post(ROOT, headers=customer, json=data).status_code == 403
    assert (
        client.post(ROOT, headers=staff, json={**data, "contract_id": str(uuid4())}).status_code
        == 403
    )
    opened = client.post(ROOT, headers=staff, json=data)
    assert opened.status_code == 201, opened.text
    assert client.post(ROOT, headers=staff, json=data).status_code == 409
    url = ROOT + "/" + opened.json()["id"]

    def step(headers, action, revision, **kwargs):
        return client.post(
            url,
            headers=headers,
            json=dict(action=action, revision=revision, note="Internal-only", **kwargs),
        )

    assert step(staff, "accept", 1).status_code == 200
    assert step(staff, "accept", 1).status_code == 409
    assert step(staff, "submit", 2).status_code == 422
    assert step(staff, "submit", 2, evidence="private-ref").status_code == 200
    assert step(staff, "verify", 3, response="ditangani").status_code == 403
    assert step(hr, "verify", 3, response="ditangani").status_code == 200
    assert step(hr, "reopen", 4).status_code == 200
    assert step(customer, "accept", 5).status_code == 403
    portal = client.get(ROOT, headers=customer)
    item = portal.json()["items"][0]
    assert [e["action"] for e in item["history"]] == [
        "open",
        "accept",
        "submit",
        "verify",
        "reopen",
    ]
    assert item["history"][3]["response"] == "ditangani" and item["status"] == "open"
    assert all(
        word not in portal.text
        for word in ("Internal-only", "private-ref", "owner_id", "actor", "IR-77")
    )
    assert client.get(ROOT, headers=peer).json()["items"] == []
    assert "private-ref" in client.get(ROOT, headers=staff).text
    # Replacing customer membership must not orphan tickets or permit stale actions.
    contract_row = {
        "office_id": office["id"],
        "service_line": "cleaning",
        "start_date": "2024-01-01",
    }

    def configure(**change):
        result = client.put(
            configuration,
            headers=staff,
            json={"user_ids": [user], "contracts": [contract_row | change]},
        )
        assert result.status_code == 200, result.text
        assert result.json()["contracts"][0]["id"] == contract

    for change in ({"status": "inactive"}, {"end_date": "2024-02-01"}):
        configure(**change)
        assert client.get(ROOT, headers=customer).status_code == 403
        assert client.get("/api/v1/client-portal/overview", headers=customer).status_code == 403
        assert client.get(ROOT, headers=staff).json()["items"] == []
        assert step(staff, "accept", 5).status_code == 403
        assert (
            client.post(ROOT, headers=staff, json=data | {"incident": "NO-77"}).status_code == 403
        )
        if "end_date" in change:
            # Extending an expired contract through the legacy editor bypasses review.
            assert (
                client.put(
                    configuration,
                    headers=staff,
                    json={"user_ids": [user], "contracts": [contract_row]},
                ).status_code
                == 409
            )
        else:
            configure()
            assert client.get(ROOT, headers=customer).json()["items"][0] == item
    monkeypatch.setattr(get_settings(), "client_complaints_enabled", False)
    assert client.get(ROOT, headers=customer).status_code == 403
