import asyncio
from datetime import date, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import DriverLicense
from tests.conftest import auth_headers, engine, secondary_headers


def test_hr_document_lifecycle_and_site_requirements(client, seed, employee):
    hr = secondary_headers(client, seed, email="training@primary.example.com", roles=["hr_admin"])
    foreign = secondary_headers(
        client,
        seed,
        email="external@foreign.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    viewer = secondary_headers(
        client, seed, email="viewer@primary.example.com", roles=["client_viewer"]
    )
    base = "/api/v1/employees/" + employee["employee_id"] + "/qualifications"
    rule = {
        "code": "KTA",
        "mandatory": True,
        "office_id": employee["office_id"],
        "reminders": [45, 10],
    }
    for header in [foreign, viewer, employee["headers"], auth_headers(client)]:
        assert client.get(base, headers=header).status_code == 403
        assert client.post(base + "/rules", headers=header, json=rule).status_code == 403

    def view():
        response = client.get(base, headers=hr)
        assert response.status_code == 200
        return response.json()

    today = date.fromisoformat(view()["day"])
    assert (
        client.post(
            base + "/rules", headers=hr, json={**rule, "office_id": str(uuid4())}
        ).status_code
        == 422
    )
    assert (
        client.post(base + "/rules", headers=hr, json={**rule, "post_id": str(uuid4())}).status_code
        == 422
    )
    assert client.post(base + "/rules", headers=hr, json=rule).status_code == 200
    assert client.post(base + "/rules", headers=hr, json=rule).status_code == 409
    doc = {
        "code": "kta",
        "valid_from": today.isoformat(),
        "expires_on": (today + timedelta(days=42)).isoformat(),
    }
    assert client.post(base, headers=hr, json={**doc, "code": "sim"}).status_code == 422
    assert client.post(base, headers=hr, json=doc).status_code == 200
    assert client.post(base, headers=hr, json=doc).status_code == 409
    alerts = client.get(base + "/reminders", headers=hr).json()
    assert alerts[0]["days"] == 42 and alerts[0]["code"] == "KTA"
    assert client.get(base + "/reminders", headers=viewer).status_code == 403
    listing = view()
    item = listing["documents"][0]
    assert item["threshold"] == 45 and item["state"] == "expiring" and listing["rules"][0]["met"]
    assert client.delete(base + "/documents/" + item["id"], headers=hr).status_code == 200
    assert not view()["rules"][0]["met"]
    assert (
        client.delete(base + "/rules/" + listing["rules"][0]["id"], headers=hr).status_code == 200
    )
    assert not view()["rules"]


def test_expired_license_for_mandatory_post_only(client, seed, employee):
    admin = auth_headers(client)
    hr = secondary_headers(
        client, seed, email="certificates@primary.example.com", roles=["hr_admin"]
    )
    base = "/api/v1/employees/" + employee["employee_id"] + "/qualifications"
    site = employee["office_id"]

    async def issue():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                DriverLicense(
                    employee_id=UUID(employee["employee_id"]),
                    organization_id=seed["org"].id,
                    category="test",
                    license_class="A",
                    expires_on=date(2031, 3, 31),
                    document=b"synthetic-document-number",
                )
            )

    asyncio.run(issue())

    def post(code, mandatory):
        key = client.post(
            "/api/v1/roster/posts",
            headers=admin,
            json={"office_id": site, "code": code, "name": code, "service_line": "security"},
        ).json()["id"]
        result = client.post(
            base + "/rules",
            headers=hr,
            json={"code": "SIM", "mandatory": mandatory, "office_id": site, "post_id": key},
        )
        assert result.status_code == 200
        return key

    mandatory = post("MOBILE", True)
    optional = post("LOBBY", False)

    def assign(post_id, day):
        return client.post(
            "/api/v1/roster/assignments",
            headers=admin,
            json={
                "office_id": site,
                "employee_id": employee["employee_id"],
                "post_id": post_id,
                "service_line": "security",
                "duty_date": day,
                "planned_start": day + "T08:00:00+07:00",
                "planned_end": day + "T16:00:00+07:00",
            },
        )

    assert assign(mandatory, "2031-03-31").status_code == 201
    blocked = assign(mandatory, "2031-04-01")
    assert blocked.status_code == 409 and "wajib" in blocked.text
    assert "synthetic-document-number" not in blocked.text + client.get(base, headers=hr).text
    assert assign(optional, "2031-04-01").status_code == 201
