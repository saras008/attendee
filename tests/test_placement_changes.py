import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import placement_service as placements
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_auth_placement import _office


def test_month_boundary_transfer_and_atomic_retry(client, seed, employee, monkeypatch):
    admin = auth_headers(client)
    destination = _office(client, seed, "Gedung Baru", "BARU")
    extra = _office(client, seed, "Tambahan", "EXT")
    path = "/api/v1/employees/" + employee["employee_id"]
    url = path + "/placements"
    before = datetime(2031, 3, 30, 12, tzinfo=UTC)
    monkeypatch.setattr(placements, "utcnow", lambda: before)
    assert (
        client.post(path + "/offices", headers=admin, json={"office_id": extra}).status_code == 201
    )
    data = {"office_id": destination, "effective_on": "2031-04-01"}

    def sites():
        return {
            row["office_id"]: row["is_primary"]
            for row in client.get(path + "/offices", headers=admin).json()
        }

    def history():
        return client.get(url, headers=admin).json()

    foreign = secondary_headers(
        client,
        seed,
        email="outside@foreign.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    assert client.get(url, headers=foreign).status_code == 403
    assert client.post(url, headers=employee["headers"], json=data).status_code == 403
    preview = client.post(url, headers=admin, json=data)
    assert preview.status_code == 200
    impact = preview.json()
    assert impact["from"]["id"] == employee["office_id"] and impact["timezone"] == "Asia/Jakarta"
    assert "policies" in impact and "old_grants" in impact and impact["open"] == 0
    assert client.post(url, headers=admin, json={**data, "preview": {}}).status_code == 409
    data["preview"] = impact
    change = client.post(url, headers=admin, json=data).json()
    assert change["state"] == "scheduled"
    assert client.post(url, headers=admin, json=data).status_code == 409
    instant = datetime(2031, 3, 31, 17, tzinfo=UTC)

    async def process(at):
        async with AsyncSession(engine) as db, db.begin():
            await placements.execute_due(db, UUID(change["id"]), at)

    asyncio.run(process(instant - timedelta(seconds=1)))
    assert sites() == {employee["office_id"]: True, extra: False}

    async def fail(*args):
        raise RuntimeError("synthetic")

    with monkeypatch.context() as patch:
        patch.setattr(placements, "audit", fail)
        with pytest.raises(RuntimeError, match="synthetic"):
            asyncio.run(process(instant))
    assert sites() == {employee["office_id"]: True, extra: False}
    assert history()[0]["state"] == "scheduled"
    assert history()[1]["effective_until"] is None
    asyncio.run(process(instant))
    asyncio.run(process(instant))
    assert sites() == {destination: True, extra: False}
    results = history()
    assert results[0]["state"] == "applied"
    assert results[1]["locations"] == impact["current"]
    assert results[1]["effective_until"] == results[0]["effective_at"]
    assert results[0]["effective_until"] is None
    assert len([row for row in results if row["kind"] == "transfer"]) == 1


def test_cancel_and_changed_impact_require_new_review(client, seed, employee, monkeypatch):
    admin = auth_headers(client)
    path = "/api/v1/employees/" + employee["employee_id"]
    url = path + "/placements"
    destination = _office(client, seed, "Tujuan", "TUJ")
    data = {"office_id": destination, "effective_on": "2031-04-01"}
    monkeypatch.setattr(placements, "utcnow", lambda: datetime(2031, 3, 30, tzinfo=UTC))

    def schedule():
        preview = client.post(url, headers=admin, json=data).json()
        return client.post(url, headers=admin, json={**data, "preview": preview}).json()["id"]

    first = schedule()
    assert client.delete(url + "/" + first, headers=admin).status_code == 200
    second = schedule()
    assert (
        client.patch(
            "/api/v1/offices/" + destination + "/status", headers=admin, json={"status": "inactive"}
        ).status_code
        == 200
    )

    async def process():
        async with AsyncSession(engine) as db, db.begin():
            await placements.execute_due(db, UUID(second), datetime(2031, 4, 1, tzinfo=UTC))

    asyncio.run(process())
    statuses = {row["id"]: row["state"] for row in client.get(url, headers=admin).json()}
    assert statuses[first] == "cancelled" and statuses[second] == "review"
    assert (
        client.get(path + "/offices", headers=admin).json()[0]["office_id"] == employee["office_id"]
    )


def test_immediate_promotion_binds_review_date_and_preserves_grants(
    client, seed, employee, monkeypatch
):
    hr = secondary_headers(client, seed, email="placement@primary.example.com", roles=["hr_admin"])
    person = employee["employee_id"]
    path = "/api/v1/employees/" + person
    destination = _office(client, seed, "Lokasi kedua", "SECOND")
    url = path + "/placements"
    instant = datetime(2031, 4, 1, 3, tzinfo=UTC)
    monkeypatch.setattr(placements, "utcnow", lambda: instant)
    assert (
        client.post(path + "/offices", headers=hr, json={"office_id": destination}).status_code
        == 201
    )
    body = {"office_id": destination, "effective_on": "2031-04-01"}
    before = client.get(path + "/account", headers=hr).json()["roles"]
    preview = client.post(url, headers=hr, json=body).json()
    assert preview["daily"] == [] and preview["patterns"] == []
    assert (
        client.post(url, headers=hr, json={**body, "effective_on": "2031-03-31"}).status_code == 422
    )
    assert (
        client.post(
            url, headers=hr, json={**body, "effective_on": "2031-04-02", "preview": preview}
        ).status_code
        == 409
    )
    assert (
        client.post(url, headers=hr, json={**body, "preview": preview}).json()["state"] == "applied"
    )
    sites = client.get(path + "/offices", headers=hr).json()
    assert len(sites) == 1 and sites[0]["office_id"] == destination and sites[0]["is_primary"]
    assert client.get(path + "/account", headers=hr).json()["roles"] == before


def test_open_attendance_blocks_immediate_transfer(client, seed, employee):
    from app.models.entities import AttendanceRecord

    admin = auth_headers(client)
    path = "/api/v1/employees/" + employee["employee_id"]
    url = path + "/placements"
    destination = _office(client, seed, "Lokasi baru", "TUJ-2")
    now = datetime.now(UTC)

    async def check_in():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                AttendanceRecord(
                    organization_id=seed["org"].id,
                    employee_id=employee["employee_id"],
                    office_id=employee["office_id"],
                    attendance_type="check_in_out",
                    status="pending",
                    actual_check_in=now,
                    occurred_at=now,
                    idempotency_key="open-transfer-22",
                    latitude=-6.2,
                    longitude=106.8,
                    gps_accuracy=10,
                    verification_metadata={},
                )
            )

    asyncio.run(check_in())
    day = now.astimezone(placements.local_zone("Asia/Jakarta")).date()
    data = {"office_id": destination, "effective_on": day.isoformat()}
    preview = client.post(url, headers=admin, json=data).json()
    assert preview["open"] == 1
    assert client.post(url, headers=admin, json={**data, "preview": preview}).status_code == 409
    assert (
        client.get(path + "/offices", headers=admin).json()[0]["office_id"] == employee["office_id"]
    )
