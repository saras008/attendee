import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.driver import retention
from app.models.entities import Employee, Position
from tests.conftest import engine, secondary_headers
from tests.test_driver_trips import fleet, ROUTE, TRIPS


def test_scoped_settings_and_retention(client, seed, fleet, monkeypatch):
    worker, boss, vehicles, proof, _ = fleet
    user = worker["headers"]
    hr = secondary_headers(client, seed, email="retention@example.com", roles=["hr_admin"])
    root = f"/api/v1/driver/organizations/{seed['org'].id}"
    settings = client.get(root + "/registry", headers=hr).json()["settings"]
    position = uuid4()

    async def set_position():
        async with AsyncSession(engine) as db:
            db.add(Position(id=position, organization_id=seed["org"].id, name="Staff", code="STAFF"))
            await db.flush()
            person = await db.get(Employee, UUID(worker["employee_id"]))
            person.position_id = position
            await db.commit()
    asyncio.run(set_position())
    bad = dict(settings, overrides=[dict(office_id=str(uuid4()), offline=True)])
    assert client.put(root + "/settings", headers=hr, json=bad).status_code == 422
    settings.update(overrides=[dict(office_id=worker["office_id"], max_distance_km=5),
                               dict(office_id=worker["office_id"], position_id=str(position), trip_minutes=80)],
                    retention_days=dict(license=5, odometer=1, correction=1, trip=10, vehicle=5, emergency=1))
    saved = client.put(root + "/settings", headers=hr, json=settings)
    assert saved.status_code == 200, saved.text
    version = saved.json()["version"]

    def run(kind, ids=None, actor=hr):
        return client.post(root + "/retention", headers=actor, json=dict(
            kind=kind, preview=ids is None, ids=ids or [], version=version))

    assert run("license", actor=user).status_code == 403
    path = root + "/licenses/" + worker["employee_id"]
    data = dict(category="Operasional", license_class="A", expires_on="2099-01-01", photo=proof["photo"])
    for i in (1, 2):
        assert client.put(path, headers=hr, json=dict(data, version=i, number=f"TEST-{i}")).status_code == 200
    doc = root + "/documents/license/" + worker["employee_id"]
    assert client.get(doc+"?version=2", headers=hr).json()["number"] == "TEST-1"
    assert run("license").json()["ids"] == []
    key = client.post(TRIPS, headers=user, json=dict(proof, route=ROUTE, vehicle_id=vehicles[0], km=100)).json()["id"]
    trip = TRIPS + "/" + key
    result = client.post(trip+"/finish", headers=user, json=dict(proof, action="complete", km=110))
    assert "distance" in result.json()["flags"]
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(retention, "utcnow", lambda: now + timedelta(days=20))
    assert run("license").json()["ids"] == []
    assert run("odometer", [key]).status_code == 409
    assert client.post(trip+"/review", headers=boss, json=dict(action="approve", note="Checked")).status_code == 200
    archives = run("license").json()["ids"]
    assert len(archives) == 2
    assert run("license", archives).status_code == 200
    assert client.get(doc+"?version=2", headers=hr).status_code == 404
    assert client.get(doc, headers=hr).json()["number"] == "TEST-2"
    assert run("odometer").json()["ids"] == [key]
    change = client.post(trip+"/corrections", headers=user, json=dict(reason="KM", end_km=111, photo=proof["photo"]))
    assert change.status_code == 201
    assert run("odometer", [key]).status_code == 409
    decision = dict(action="approve", note="Checked", correction_id=change.json()["id"])
    assert client.post(trip+"/review", headers=boss, json=decision).status_code == 200
    assert run("odometer", [key]).status_code == 200
    assert client.get(trip+"/evidence/start", headers=boss).status_code == 409
    assert run("trip").json()["ids"] == []
    assert run("correction", [decision["correction_id"]]).status_code == 200
    assert run("trip", [key]).status_code == 200


def test_sos_holds_archived_vehicle_and_retention_is_versioned(client, seed, fleet, monkeypatch):
    worker, boss, vehicles, proof, _ = fleet
    user = worker["headers"]
    hr = secondary_headers(client, seed, email="documents@example.com", roles=["hr_admin"])
    root = f"/api/v1/driver/organizations/{seed['org'].id}"
    settings = client.get(root + "/registry", headers=hr).json()["settings"]
    settings["retention_days"] = {"vehicle": 5, "emergency": 7}
    version = client.put(root + "/settings", headers=hr, json=settings).json()["version"]
    vehicle = dict(brand="Example", model="Test", kind="Mobil", plate="B1230", ownership="company",
                   status="active", photo=proof["photo"])
    for v in (1, 2):
        result = client.put(root + "/vehicles/" + vehicles[0], headers=hr, json=dict(vehicle, version=v))
        assert result.status_code == 200, result.text
    doc = root + "/documents/vehicle/" + vehicles[0] + "?version=2"
    assert client.get(doc, headers=hr).status_code == 200
    key = client.post(TRIPS, headers=user, json=dict(proof, route=ROUTE, vehicle_id=vehicles[0], km=100)).json()["id"]
    sos = "/api/v1/driver/sos"
    now = datetime.now(timezone.utc)
    alert = dict(id=str(uuid4()), at=now.isoformat(), category="breakdown")
    assert client.post(sos, headers=user, json=alert).status_code == 200
    assert client.post(TRIPS + "/" + key + "/finish", headers=user,
                       json=dict(proof, action="complete", km=110)).status_code == 200
    monkeypatch.setattr(retention, "utcnow", lambda: now + timedelta(days=8))
    path = root + "/retention"
    run = dict(version=version, kind="vehicle")
    assert client.post(path, headers=hr, json=run).json()["ids"] == []
    for action in ("acknowledge", "resolve"):
        assert client.post(sos + "/" + alert["id"] + "/" + action, headers=boss).status_code == 200
    ids = client.post(path, headers=hr, json=run).json()["ids"]
    assert len(ids) == 1
    assert client.post(path, headers=hr, json=dict(run, ids=ids, preview=False, version=version-1)).status_code == 409
    assert client.post(path, headers=hr, json=dict(run, ids=ids, preview=False)).status_code == 200
    assert client.get(doc, headers=hr).status_code == 404
    assert client.post(path, headers=hr, json=dict(run, kind="emergency")).json()["ids"] == [alert["id"]]
    assert client.post(path, headers=hr, json=dict(run, kind="emergency", ids=[alert["id"]], preview=False)).status_code == 200
    assert client.get(sos, headers=user).json() == []
