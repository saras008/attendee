from tests.conftest import auth_headers, secondary_headers


def test_create_organization(client, seed):
    headers = auth_headers(client)
    response = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"name": "Acme", "code": "ACME", "email": "hr@acme.example.com"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["code"] == "ACME"
    assert body["status"] == "active"
    assert body["id"] != str(seed["org"].id)


def test_duplicate_organization_code(client, seed):
    headers = auth_headers(client)
    payload = {"name": "Duplicate", "code": "DUP"}
    assert client.post("/api/v1/organizations", headers=headers, json=payload).status_code == 201
    response = client.post("/api/v1/organizations", headers=headers, json=payload)
    assert response.status_code == 409


def test_create_organization_requires_super_admin(client, seed):
    headers = secondary_headers(client, seed, email="hr@primary.example.com", roles=["hr_admin"])
    response = client.post(
        "/api/v1/organizations", headers=headers, json={"name": "Nope", "code": "NOPE"}
    )
    assert response.status_code == 403


def test_cross_organization_access_denied(client, seed):
    headers = secondary_headers(client, seed, email="hr2@primary.example.com", roles=["hr_admin"])
    response = client.get(f"/api/v1/organizations/{seed['other'].id}", headers=headers)
    assert response.status_code == 403


def test_list_organizations_pagination_and_search(client, seed):
    headers = auth_headers(client)
    for code in ("AAA", "AAB", "ABB"):
        client.post(
            "/api/v1/organizations", headers=headers, json={"name": code, "code": code}
        )
    response = client.get(
        "/api/v1/organizations", headers=headers,
        params={"search": "AA", "page": 1, "page_size": 2, "sort_by": "code", "sort_dir": "asc"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["page"] == 1 and body["page_size"] == 2
    assert body["total"] == 2
    assert [item["code"] for item in body["items"]] == ["AAA", "AAB"]


def test_hr_admin_can_update_own_organization(client, seed):
    headers = secondary_headers(client, seed, email="hr3@primary.example.com", roles=["hr_admin"])
    response = client.patch(
        f"/api/v1/organizations/{seed['org'].id}", headers=headers, json={"name": "Renamed"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Renamed"


def test_auditor_cannot_update_organization(client, seed):
    headers = secondary_headers(client, seed, email="audit@primary.example.com", roles=["auditor"])
    response = client.patch(
        f"/api/v1/organizations/{seed['org'].id}", headers=headers, json={"name": "Nope"}
    )
    assert response.status_code == 403


def test_bootstrap_owner_and_archived_organizations(seed):
    import asyncio
    from datetime import datetime, timezone

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.bootstrap import bootstrap_organization
    from app.models.entities import Organization
    from tests.conftest import engine

    async def check():
        async with AsyncSession(engine) as db:
            await db.execute(text("CREATE TEMP TABLE organizations (LIKE public.organizations INCLUDING ALL) ON COMMIT DROP"))
            owner = await bootstrap_organization(db)
            assert (owner.code, owner.name) == ("GRM", "Griya Resik Mandiri")
            assert (await bootstrap_organization(db)).id == owner.id
            legacy = Organization(code="DEFAULT", name="Default Organization",
                                  created_at=datetime(2020, 1, 1, tzinfo=timezone.utc))
            db.add(legacy)
            await db.flush()
            assert (await bootstrap_organization(db)).id == owner.id
            legacy.deleted_at = datetime.now(timezone.utc)
            owner.status = "inactive"
            await db.flush()
            assert await bootstrap_organization(db) is None
            assert await db.scalar(text("SELECT count(*) FROM organizations")) == 2

    asyncio.run(check())
