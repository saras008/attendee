import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.approval_service import review_version
from app.models.entities import (
    AttendanceApproval,
    AttendanceAuditLog,
    AttendanceException,
    AttendanceRecord,
    AuditLog,
    Employee,
    RosterAssignment,
    RosterPost,
)
from tests.conftest import auth_headers, engine, secondary_headers

BASE = "/api/v1/attendance/approvals/bulk"


def test_150_duties_preview_independent_review_stale_conflict_and_replay(client, seed, employee):
    org = seed["org"].id
    site = UUID(employee["office_id"])
    admin = auth_headers(client)
    other = secondary_headers(
        client, seed, email="second33@primary.example.com", roles=["hr_admin"]
    )
    foreign = secondary_headers(
        client,
        seed,
        email="foreign33@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    start = datetime(2031, 12, 31, 15, tzinfo=UTC)

    async def arrange():
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(organization_id=org, office_id=site, name="Pintu", code="P33")
            people = [
                Employee(organization_id=org, employee_number=f"T33-{i}", full_name=f"Test {i}")
                for i in range(150)
            ]
            db.add_all([post, *people])
            await db.flush()
            duties = [
                RosterAssignment(
                    organization_id=org,
                    office_id=site,
                    employee_id=p.id,
                    post_id=post.id,
                    planned_start=start,
                    planned_end=start + timedelta(hours=8),
                    duty_date=start.date(),
                )
                for p in people
            ]
            db.add_all(duties)
            await db.flush()
            rows = [
                AttendanceRecord(
                    organization_id=org,
                    office_id=site,
                    employee_id=d.employee_id,
                    roster_assignment_id=d.id,
                    attendance_date=d.duty_date,
                    actual_check_in=start,
                    occurred_at=start,
                    idempotency_key=uuid4().hex,
                    status="pending",
                    attendance_status="pending_review",
                    approval_status="pending",
                    attendance_type="check_in",
                    check_in_status="pending_review",
                    source="offline",
                )
                for d in duties
            ]
            rows[2].verification_metadata = {
                "emergency_request": {"submitted_by": str(seed["admin"].id)}
            }
            db.add_all(rows)
            await db.flush()
            db.add(
                AttendanceException(
                    organization_id=org,
                    employee_id=rows[0].employee_id,
                    attendance_record_id=rows[0].id,
                    code="identity_conflict",
                )
            )
            return [r.id for r in rows]

    ids = asyncio.run(arrange())

    async def versions():
        async with AsyncSession(engine) as db:
            return {r.id: review_version(r) for r in await db.scalars(select(AttendanceRecord))}

    version = asyncio.run(versions())
    body = {
        "office_id": str(site),
        "items": [{"id": str(i), "review_version": version[i]} for i in ids],
        "decision": "approve",
        "reason": "Gangguan jaringan",
        "evidence": "Nomor tiket 33",
    }
    url = BASE + "/preview"
    assert client.post(url, headers=employee["headers"], json=body).status_code == 403
    assert (
        client.post(url, headers=admin, json={**body, "items": body["items"][:1] * 2}).status_code
        == 422
    )
    denied = client.post(url, headers=foreign, json={**body, "items": body["items"][:1]})
    assert denied.json()["items"][0]["status"] == "unavailable"
    plan = client.post(url, headers=admin, json=body)
    assert plan.status_code == 200, plan.text
    preview = plan.json()
    assert Counter(r["status"] for r in preview["items"]) == {"eligible": 148, "individual": 2}
    assert asyncio.run(versions()) == version
    execute = f"{BASE}/{preview['preview_id']}/execute"
    assert client.post(execute, headers=other, json=body).status_code == 404
    assert (
        client.post(execute, headers=admin, json={**body, "decision": "reject"}).status_code == 409
    )

    async def change():
        async with AsyncSession(engine) as db, db.begin():
            (await db.get(AttendanceRecord, ids[1])).check_in_status = "accepted"
            db.add(
                AttendanceException(
                    organization_id=org,
                    employee_id=(await db.get(AttendanceRecord, ids[3])).employee_id,
                    attendance_record_id=ids[3],
                    code="evidence_conflict",
                )
            )

    asyncio.run(change())
    result = client.post(execute, headers=admin, json=body)
    assert result.status_code == 200, result.text
    rows = result.json()["items"]
    assert [r["id"] for r in rows] == [str(i) for i in ids]
    assert [r["status"] for r in rows[:4]] == ["individual", "changed", "individual", "individual"]
    assert all(r["status"] == "approved" for r in rows[4:])
    assert client.post(execute, headers=admin, json=body).status_code == 409

    async def verify():
        async with AsyncSession(engine) as db:
            decisions = (await db.scalars(select(AttendanceApproval))).all()
            assert len(decisions) == 146 and all("Nomor tiket 33" in d.comments for d in decisions)
            assert (
                await db.scalar(
                    select(func.count(AttendanceAuditLog.id)).where(
                        AttendanceAuditLog.action == "attendance.reviewed"
                    )
                )
                == 146
            )
            log = await db.scalar(
                select(AuditLog).where(AuditLog.action == "attendance.bulk_executed")
            )
            assert log.actor_id == seed["admin"].id and len(log.after_data["results"]) == 150
            records = (await db.scalars(select(AttendanceRecord))).all()
            assert all(
                r.attendance_date == start.date() and r.actual_check_in == start for r in records
            )
            assert {r.id for r in records if r.approval_status == "pending"} == set(ids[:4])

    asyncio.run(verify())


def test_concurrent_bulk_decisions_and_period_locked_after_preview(client, seed, employee):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.models.entities import ReportEdition

    org = seed["org"].id
    site = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="other33@primary.example.com", roles=["hr_admin"])

    async def arrange():
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(organization_id=org, office_id=site, name="Gate", code="G")
            db.add(post)
            await db.flush()
            ids = []
            for day in (1, 2):
                start = datetime(2031, 5, day, 8, tzinfo=UTC)
                duty = RosterAssignment(
                    organization_id=org,
                    employee_id=person,
                    office_id=site,
                    post_id=post.id,
                    planned_start=start,
                    planned_end=start + timedelta(hours=8),
                    duty_date=start.date(),
                )
                db.add(duty)
                await db.flush()
                row = AttendanceRecord(
                    organization_id=org,
                    office_id=site,
                    employee_id=person,
                    roster_assignment_id=duty.id,
                    attendance_date=start.date(),
                    actual_check_in=start,
                    occurred_at=start,
                    idempotency_key=uuid4().hex,
                    status="pending",
                    attendance_status="pending_review",
                    approval_status="pending",
                    attendance_type="check_in",
                    check_in_status="pending_review",
                    source="offline",
                )
                db.add(row)
                await db.flush()
                ids.append(row.id)
            return ids

    ids = asyncio.run(arrange())

    async def items():
        async with AsyncSession(engine) as db:
            return [
                {"id": str(i), "review_version": review_version(await db.get(AttendanceRecord, i))}
                for i in ids
            ]

    body = {
        "office_id": str(site),
        "items": asyncio.run(items()),
        "decision": "reject",
        "reason": "Kejadian tidak cocok",
        "evidence": "Tiket 34",
    }
    plans = []
    for actor in (admin, hr):
        plan = client.post(BASE + "/preview", headers=actor, json=body)
        assert [r["status"] for r in plan.json()["items"]] == ["eligible", "eligible"]
        plans.append((actor, plan.json()["preview_id"]))

    async def lock():
        async with AsyncSession(engine) as db, db.begin():
            day = (await db.get(AttendanceRecord, ids[1])).attendance_date
            db.add(
                ReportEdition(
                    office_id=site,
                    start=day,
                    end=day,
                    payroll=True,
                    state="locked",
                    revision=1,
                    history=[],
                    snapshot={},
                )
            )

    asyncio.run(lock())
    barrier = Barrier(2)

    def submit(plan):
        actor, preview_id = plan
        barrier.wait(timeout=10)
        response = client.post(f"{BASE}/{preview_id}/execute", headers=actor, json=body)
        assert response.status_code == 200, response.text
        return [item["status"] for item in response.json()["items"]]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, plans))
    assert sorted(results) == [["changed", "locked"], ["rejected", "locked"]]

    async def verify():
        async with AsyncSession(engine) as db:
            assert await db.scalar(select(func.count(AttendanceApproval.id))) == 1
            assert (await db.get(AttendanceRecord, ids[1])).approval_status == "pending"

    asyncio.run(verify())
