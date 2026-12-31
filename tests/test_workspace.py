from datetime import UTC, datetime, timedelta
from uuid import uuid4

from tests.conftest import auth_headers, secondary_headers
from tests.test_site_clients_api import URL, _payload

W = "/api/v1/workspace"
G = W + "/grants"


def test_delegation(client, seed, monkeypatch):
    admin = auth_headers(client)
    site = client.post(URL, json=_payload(), headers=admin).json()
    hr = secondary_headers(client, seed, email="hr@primary.example.com", roles=["hr_admin"])
    reader = secondary_headers(
        client, seed, email="reader@primary.example.com", roles=["supervisor"]
    )
    other = secondary_headers(
        client,
        seed,
        email="other@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )

    def uid(headers):
        return client.get("/api/v1/auth/me", headers=headers).json()["id"]

    now = datetime.now(UTC)
    body = {
        "recipient": uid(reader),
        "office_id": site["id"],
        "starts": now.isoformat(),
        "ends": (now + timedelta(hours=1)).isoformat(),
        "reason": "Tugas jaga",
    }
    assert client.post(G, json={**body, "recipient": uid(other)}, headers=hr).status_code == 403

    def request():
        response = client.post(G, json=body, headers=hr)
        assert response.status_code == 200, response.text
        return G + "/" + response.json()["id"]

    key = request()
    for headers in [hr, reader, other]:
        assert client.post(key + "/approve", headers=headers).status_code == 403
    assert client.post(key + "/read", headers=reader).status_code == 403
    assert client.post(key + "/approve", headers=admin).status_code == 200
    assert client.post(key + "/read", headers=reader).json()["personnel_count"] == 0
    assert client.post(G, json={**body, "recipient": uid(hr)}, headers=reader).status_code == 403
    assert client.post(key + "/revoke", headers=hr).status_code == 200
    assert client.post(key + "/read", headers=reader).status_code == 403
    log = client.get(
        "/api/v1/audit-logs", headers=admin, params={"resource_id": key.rsplit("/", 1)[1]}
    ).json()
    assert {item["action"] for item in log["items"]} == {
        "site_summary.requested",
        "site_summary.approve",
        "site_summary.read",
        "site_summary.revoke",
    }
    assert "Tugas jaga" not in str(log)
    key = request()
    assert client.post(key + "/approve", headers=admin).status_code == 200
    monkeypatch.setattr("app.api.v1.endpoints.workspace.utcnow", lambda: now + timedelta(hours=1))
    assert client.post(key + "/read", headers=reader).status_code == 403

    async def daily():
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import AsyncSession

        from app.models.entities import AccessReport, Organization
        from app.services.employment_review import review
        from tests.conftest import engine

        async with AsyncSession(engine) as db, db.begin():
            org = await db.get(Organization, seed["org"].id)
            await review(db, org, now + timedelta(hours=1))
            report = await db.scalar(
                select(AccessReport).where(AccessReport.organization_id == org.id)
            )
            assert any(
                f["user_id"] == body["recipient"]
                and "Pelimpahan ringkasan lokasi kedaluwarsa" in f["issues"]
                for f in report.findings
            )

    import asyncio

    asyncio.run(daily())


def test_options_and_conflict(client, seed):
    admin = auth_headers(client)
    site = client.post(URL, json=_payload(), headers=admin).json()
    value = {"version": 0, "office_id": site["id"], "compact": True}
    assert client.put(W, json=value, headers=admin).json()["options"]["office_id"] == site["id"]
    assert client.put(W, json=value, headers=admin).status_code == 409
    assert client.put(W, json={**value, "alarms": False}, headers=admin).status_code == 422
    assert (
        client.put(
            W, json={**value, "office_id": str(uuid4()), "version": 1}, headers=admin
        ).json()["options"]["office_id"]
        is None
    )
    path = URL + "/" + site["id"]
    for region, status in [("A", 200), ("B", 409)]:
        assert (
            client.patch(
                path, json={"region": region, "expected_version": site["version"]}, headers=admin
            ).status_code
            == status
        )
    assert (
        client.get(URL + "?sort=-personnel_count", headers=admin).json()["items"][0]["region"]
        == "A"
    )


def test_removed_grant_clears_preference_and_blocks_summary(client, seed):
    import asyncio
    from uuid import UUID

    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.entities import UserRole
    from tests.conftest import engine

    admin = auth_headers(client)
    site = client.post(URL, json=_payload(), headers=admin).json()
    sender = secondary_headers(
        client,
        seed,
        email="local@primary.example.com",
        roles=["office_admin", "supervisor"],
        office_id=UUID(site["id"]),
    )
    reader = secondary_headers(client, seed, email="team@primary.example.com", roles=["hr_admin"])
    uid = UUID(client.get("/api/v1/auth/me", headers=sender).json()["id"])
    recipient = client.get("/api/v1/auth/me", headers=reader).json()["id"]
    value = {"version": 0, "office_id": site["id"]}
    assert client.put(W, json=value, headers=sender).json()["options"]["office_id"] == site["id"]
    assert client.get(W, headers=admin).json()["options"]["office_id"] is None
    now = datetime.now(UTC)
    body = {
        "recipient": recipient,
        "office_id": site["id"],
        "starts": now.isoformat(),
        "ends": (now + timedelta(hours=1)).isoformat(),
        "reason": "Tugas jaga",
    }
    grant = client.post(G, json=body, headers=sender)
    assert grant.status_code == 200, grant.text
    key = G + "/" + grant.json()["id"]
    assert client.post(key + "/approve", headers=reader).status_code == 403
    assert client.post(key + "/approve", headers=admin).status_code == 200
    assert client.post(key + "/read", headers=reader).status_code == 200

    async def remove():
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(
                delete(UserRole).where(
                    UserRole.user_id == uid, UserRole.office_id == UUID(site["id"])
                )
            )

    asyncio.run(remove())
    assert client.post(key + "/read", headers=reader).status_code == 403
    options = client.get(W, headers=sender).json()["options"]
    assert options["office_id"] is None and options["version"] == 2
    assert client.get(W, headers=sender).json()["options"] == options


def test_audit_order_and_paging(client, seed):
    headers = auth_headers(client)
    for name in ("Timur", "Barat"):
        assert (
            client.post(
                URL, json=_payload(site_name=name, code=name.upper()), headers=headers
            ).status_code
            == 201
        )

    def first(order):
        result = client.get(
            "/api/v1/audit-logs",
            params={"action": "office.created", "sort_dir": order, "page_size": 1},
            headers=headers,
        ).json()
        assert result["pages"] == 2
        return result["items"][0]["after_data"]["code"]

    assert first("asc") == "TIMUR"
    assert first("desc") == "BARAT"
