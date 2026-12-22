import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CommandNotification
from tests.conftest import auth_headers, engine


def _add_notification(*, organization_id, office_id, title):
    async def insert():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(CommandNotification(
                organization_id=organization_id,
                office_id=office_id,
                notification_type="sos",
                priority="critical",
                title=title,
                body="Notifikasi uji untuk satpam.",
                payload={"source": "test"},
            ))
            await db.commit()

    asyncio.run(insert())


def test_field_guard_reads_and_acknowledges_own_office_notifications(client, seed, employee):
    _add_notification(
        organization_id=seed["org"].id,
        office_id=employee["office_id"],
        title="SOS di lokasi tugas",
    )

    response = client.get("/api/v1/guard/notifications", headers=employee["headers"])
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert any(item["title"] == "SOS di lokasi tugas" for item in items)

    target = next(item for item in items if item["title"] == "SOS di lokasi tugas")
    ack = client.post(
        f"/api/v1/guard/notifications/{target['id']}/ack",
        headers=employee["headers"],
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["acknowledged_at"] is not None


def test_field_guard_cannot_see_org_wide_notification(client, seed, employee):
    other_office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        json={
            "name": "Office Lain", "code": "OTHER-OFFICE",
            "address": "Jl. Lain", "latitude": -6.3, "longitude": 106.9,
            "geofence_radius": 100,
        },
    )
    assert other_office.status_code == 201, other_office.text
    _add_notification(
        organization_id=seed["org"].id,
        office_id=other_office.json()["id"],
        title="SOS di lokasi lain",
    )
    _add_notification(
        organization_id=seed["org"].id,
        office_id=None,
        title="Notifikasi seluruh organisasi",
    )

    response = client.get("/api/v1/guard/notifications", headers=employee["headers"])
    assert response.status_code == 200, response.text
    titles = [item["title"] for item in response.json()["items"]]
    assert "SOS di lokasi lain" not in titles
    assert "Notifikasi seluruh organisasi" not in titles
