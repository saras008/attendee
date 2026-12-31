import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.policy_versions import record_legacy
from app.core.timezones import local_now, local_today
from app.models.entities import (
    AttendancePolicy, AttendancePolicyVersion as Version, AttendanceRecord, AttendanceSession,
    AuditLog, InstallationKey, OfflineGrant, PersonalBinding, PolicyNotice, RosterAssignment,
    RosterPost,
)
from tests.conftest import auth_headers, engine, secondary_headers

ROOT = "/api/v1/admin/attendance-policies"


def test_catalog_impact_simulation_and_draft_protection(client, seed, employee):
    admin = auth_headers(client)
    office = employee["office_id"]
    org_id = seed["org"].id
    start = (local_now(seed["org"].timezone) + timedelta(days=1)).replace(
        hour=8, minute=0, second=0, microsecond=0
    )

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


def test_delete_draft_series_requires_only_never_effective_drafts_and_cleans_notices(client, seed, employee):
    admin = auth_headers(client)
    org_id = seed["org"].id
    start = (local_today(seed["org"].timezone) + timedelta(days=1)).isoformat()

    def draft(code, grace):
        response = client.post(ROOT + "/drafts", headers=admin, json={
            "code": code, "name": code, "reason": "Fixture", "effective_from": start,
            "rules": {"grace_period_minutes": grace},
        })
        assert response.status_code == 201, response.text
        return response.json()

    first = draft("MULTI", 5)
    second = draft("MULTI", 6)
    assert second["series_id"] == first["series_id"] and second["version"] == 2
    single = draft("SOLO", 7)
    referenced = draft("REF", 8)
    recorded = draft("REC", 9)
    granted = draft("GRANT", 10)
    pending_first = draft("PENDING", 11)
    pending_second = draft("PENDING", 12)
    mixed_first = draft("MIXED", 13)
    mixed_second = draft("MIXED", 14)

    async def arrange():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            base = await db.scalar(select(AttendancePolicy).where(
                AttendancePolicy.organization_id == org_id
            ))
            await record_legacy(db, base, "Fixture migration")
            session = AttendanceSession(
                organization_id=org_id, employee_id=UUID(employee["employee_id"]),
                office_id=UUID(employee["office_id"]), policy_id=UUID(referenced["id"]),
                event_type="check_in", status="issued", session_token_hash="x" * 64,
                biometric_verification_session_id=uuid4(),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            key = InstallationKey(
                organization_id=org_id, installation_hash=uuid4().hex, fingerprint=uuid4().hex,
                public_key=b"synthetic", assurance="software", purpose="personal",
            )
            db.add_all([
                PolicyNotice(organization_id=org_id, user_id=seed["admin"].id,
                             event=f"{first['id']}:submitted", message="stale", email_pending=False),
                PolicyNotice(organization_id=org_id, user_id=seed["admin"].id,
                             event=f"{second['id']}:submitted", message="stale", email_pending=False),
                PolicyNotice(organization_id=org_id, user_id=seed["admin"].id,
                             event=f"{single['id']}:submitted", message="stale", email_pending=False),
                AttendanceRecord(
                    organization_id=org_id, employee_id=UUID(employee["employee_id"]),
                    office_id=UUID(employee["office_id"]), attendance_type="check_in",
                    occurred_at=datetime.now(timezone.utc), idempotency_key="record-policy-ref",
                    policy_snapshot={"policy_id": recorded["id"]},
                ),
                session, key,
            ])
            await db.flush()
            binding = PersonalBinding(
                organization_id=org_id, user_id=seed["admin"].id,
                employee_id=UUID(employee["employee_id"]), key_id=key.id, purpose="personal",
                state="active", actor_id=seed["admin"].id, reason="Fixture",
            )
            db.add(binding)
            await db.flush()
            db.add(OfflineGrant(
                session_id=session.id, binding_id=binding.id,
                workday=datetime.now(timezone.utc).date(),
                policy={"policy_id": granted["id"]},
                issued_at=datetime.now(timezone.utc),
                capture_until=datetime.now(timezone.utc) + timedelta(hours=1),
            ))
            pending = await db.get(Version, UUID(pending_second["id"]))
            pending.approval_status = "pending"
            mixed = await db.get(Version, UUID(mixed_first["id"]))
            mixed.status, mixed.approval_status = "inactive", "approved"
            await db.commit()

    asyncio.run(arrange())
    catalog = client.get(ROOT + "/catalog", headers=admin).json()
    legacy = next(item for item in catalog["items"] if item["legacy"])
    url = ROOT + "/series/" + second["series_id"]
    assert client.delete(
        f"{ROOT}/series/{legacy['series_id']}?reason=Legacy", headers=admin
    ).status_code == 409
    assert client.delete(url, headers=admin).status_code == 422
    assert client.delete(url, headers=admin, params={"reason": "   "}).status_code == 422
    other = secondary_headers(client, seed, email="other-policy@example.com", roles=["hr_admin"],
                              organization_id=seed["other"].id)
    assert client.delete(url + "?reason=Test", headers=other).status_code == 404
    assert client.delete(url + "?reason=Test", headers=employee["headers"]).status_code == 403
    for blocked in (
        referenced, recorded, granted,
        {"series_id": pending_second["series_id"]},
        {"series_id": mixed_first["series_id"]},
    ):
        assert client.delete(
            f"{ROOT}/series/{blocked['series_id']}?reason=Test", headers=admin
        ).status_code == 409
    assert client.delete(
        f"{ROOT}/drafts/{mixed_second['id']}", headers=admin
    ).status_code == 204
    response = client.delete(url, headers=admin, params={"reason": "  Draf usang  "})
    assert response.status_code == 204, response.text
    assert client.delete(f"{ROOT}/drafts/{single['id']}", headers=admin).status_code == 204
    codes = {item["code"] for item in client.get(ROOT + "/catalog", headers=admin).json()["items"]}
    assert "MULTI" not in codes and "SOLO" not in codes

    async def verify():
        async with AsyncSession(engine) as db:
            audit = await db.scalar(select(AuditLog).where(
                AuditLog.action == "attendance_policy.deleted",
                AuditLog.resource_id == UUID(second["series_id"]),
            ))
            notices = list(await db.scalars(select(PolicyNotice).where(
                PolicyNotice.organization_id == org_id
            )))
            return audit, notices

    audit, notices = asyncio.run(verify())
    assert audit is not None and audit.metadata_json["reason"] == "Draf usang"
    assert len(audit.before_data["versions"]) == 2
    assert all(not notice.event.startswith((first["id"], second["id"], single["id"])) for notice in notices)
