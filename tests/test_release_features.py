from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo

from app.core import release_features as switches
from app.core.config import get_settings
from app.driver.files import visible
from tests.conftest import auth_headers
from tests.test_client_portal import _client_account, _office


def test_production_preview_master_cannot_enable_any_capability(monkeypatch):
    settings = get_settings().model_copy(update={"app_env": "production", "preview_pages_enabled": True})
    monkeypatch.setattr(switches, "get_settings", lambda: settings)
    for name in switches.CAPABILITIES:
        setattr(settings, name + "_enabled", None)
    assert not any(switches.enabled(key) for key in switches.CAPABILITIES)
    for name in switches.CAPABILITIES:
        setattr(settings, name + "_enabled", True)
        assert [key for key in switches.CAPABILITIES if switches.enabled(key)] == [name]
        assert not switches.portal_company_enabled(UUID(int=1))
        for kind, feature in [("complaint", "client_complaints"), ("schedule", "client_requests"),
                              ("timesheet", "client_documents"), ("bko", "roster")]:
            assert visible(SimpleNamespace(kind=kind), "hr") is (name == feature)
        setattr(settings, name + "_enabled", False)


def test_only_pilot_with_live_contract_under_portal_only_rollout(client, seed, monkeypatch):
    site = _office(client, seed, "PILOT-71")
    admin = auth_headers(client)
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    customers = []
    for code, service in [("FIRST", "security"), ("SECOND", "cleaning")]:
        headers, user = _client_account(client, seed, site, f"{code.lower()}@pilot.example.com")
        contract = {"office_id": site["id"], "service_line": service,
                    "start_date": str(today - timedelta(days=30))}
        response = client.post("/api/v1/client-portal/admin/customers", headers=admin, json={
            "name": code, "code": code, "contracts": [contract], "user_ids": [user],
        })
        assert response.status_code == 201, response.text
        customers.append((headers, response.json()["id"], user, contract))
    pilot, company, user, contract = customers[0]
    other = customers[1][0]
    config = get_settings().model_copy(update={"app_env": "production", "client_portal_enabled": True,
                                               "client_portal_pilot_ids": {UUID(company)}})
    monkeypatch.setattr(switches, "get_settings", lambda: config)
    url = "/api/v1/client-portal/overview"
    result = client.get(url, headers=pilot)
    assert result.status_code == 200, result.text
    assert result.json()["billing_reports"] == result.json()["roster"] == []
    assert client.get(url, headers=other).status_code == 403
    for actor, expected in [(pilot, True), (other, False)]:
        body = client.get("/api/v1/auth/permissions", headers=actor).json()
        assert body["permissions"]["client_portal.read"] is expected
        assert body["release_features"]["client_portal"] is expected
        assert not body["release_features"]["billing"]
    for path in ["billing/runs", "roster/posts", "roster/assignments", "roster/bko/offices"]:
        assert client.get("/api/v1/" + path, headers=admin).status_code == 403
    assert client.get("/api/v1/roster/handovers", headers=admin).status_code == 200
    config.billing_enabled = True
    assert client.get("/api/v1/billing/runs", headers=admin).status_code == 200
    assert client.get("/api/v1/roster/posts", headers=admin).status_code == 403
    config.billing_enabled = False
    expired = client.put(f"/api/v1/client-portal/admin/customers/{company}/configuration", headers=admin,
                         json={"user_ids": [user], "contracts": [{**contract, "end_date": str(today - timedelta(days=1))}]})
    assert expired.status_code == 200, expired.text
    assert client.get(url, headers=pilot).status_code == 403
    assert client.get("/api/v1/reports/attendance", headers=pilot).status_code == 403
    config.client_portal_enabled = False
    assert client.get(url, headers=admin).status_code == 403
