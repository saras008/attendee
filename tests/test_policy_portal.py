import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.policy_versions import record_legacy
from app.models.entities import AttendancePolicy, AttendanceRecord, RosterAssignment, RosterPost
from tests.conftest import auth_headers, engine, secondary_headers

ROOT = "/api/v1/admin/attendance-policies"


def test_catalog_impact_simulation_and_draft_protection(client, seed, employee):
    admin = auth_headers(client)
    office = employee["office_id"]
    org_id = seed["org"].id
    start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=1, minute=0, second=0, microsecond=0)

    async def arrange():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            base = await db.scalar(select(AttendancePolicy).where(AttendancePolicy.organization_id == org_id))
            base.outside_geofence_action = "reject"
            base.effective_from = start.date()
            await record_legacy(db, base, "Test migration")
            post = RosterPost(office_id=UUID(office), organization_id=org_id, name="Post", code="P")
            db.add(post)
            await db.flush()
            duty = RosterAssignment(organization_id=org_id, office_id=UUID(office), post_id=post.id,
                                    employee_id=UUID(employee["employee_id"]), duty_date=start.date(),
                                    planned_start=start, planned_end=start + timedelta(hours=8))
            db.add(duty)
            await db.commit()
            return str(duty.id)

    assignment = asyncio.run(arrange())
    day = start.date().isoformat()
    payload = dict(name="Site", code="LOCAL", office_id=office, effective_from=day,
                   description="Site override", reason="Fixture", rules={"grace_period_minutes": 0})
    impact = client.post(ROOT + "/impact", headers=admin, json=payload)
    assert impact.status_code == 200, impact.text
    assert impact.json()["employees"] == impact.json()["shifts"] == 1
    assert impact.json()["before"]["rules"]["grace_period_minutes"] == 10
    assert impact.json()["after"]["rules"]["grace_period_minutes"] == 0
    unchanged = client.post(ROOT + "/impact", headers=admin, json={**payload, "rules": {}})
    assert unchanged.json()["employees"] == unchanged.json()["shifts"] == 0
    assert unchanged.json()["offices"] == []
    relaxed = client.post(ROOT + "/impact", headers=admin,
                          json={**payload, "rules": {"geofence_radius_meters": 200}})
    assert "Radius diperbesar" in relaxed.json()["risks"]
    assert client.post(ROOT + "/impact", headers=admin, json={
        **payload, "office_id": None, "code": "DEFAULT",
    }).json()["conflicts"] == ["DEFAULT"]
    draft = client.post(ROOT + "/drafts", headers=admin, json=payload).json()
    catalog = client.get(ROOT + "/catalog", headers=admin).json()
    assert catalog["manage"]
    assert catalog["items"][0]["description"] == "Site override"
    assert catalog["items"][0]["state"] == "draft"
    assert catalog["items"][1]["state"] == "scheduled"
    result = client.get(ROOT + "/assignments", headers=admin, params=dict(office_id=office, day=day))
    assert result.json()[0]["id"] == assignment
    simulation = dict(assignment_id=assignment, event_type="check_in", distance=101,
                      draft_id=draft["id"], local_time=day+"T08:05")
    result = client.post(ROOT + "/simulate", headers=admin, json=simulation)
    assert result.status_code == 200, result.text
    assert result.json()["verdict"] == "Ditolak"
    assert result.json()["late"] == 5
    assert result.json()["sources"]["grace_period_minutes"]["scope"] == "office"

    async def records():
        async with AsyncSession(engine) as db:
            return await db.scalar(select(func.count()).select_from(AttendanceRecord))
    assert asyncio.run(records()) == 0
    other = secondary_headers(client, seed, email="manager@other.example.com", roles=["hr_admin"],
                              organization_id=seed["other"].id)
    assert client.get(ROOT + "/catalog", headers=employee["headers"]).status_code == 403
    assert client.post(ROOT + "/impact", headers=other, json=payload).status_code == 422
    assert client.post(ROOT + "/simulate", headers=other, json=simulation).status_code == 404
    assert client.delete(ROOT + "/drafts/" + draft["id"], headers=other).status_code == 404
    assert client.delete(ROOT + "/drafts/" + catalog["items"][1]["id"], headers=admin).status_code == 409
    assert client.delete(ROOT + "/drafts/" + draft["id"], headers=admin).status_code == 204
    assert len(client.get(ROOT + "/catalog", headers=admin).json()["items"]) == 1
