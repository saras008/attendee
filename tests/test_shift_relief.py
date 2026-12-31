import asyncio
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, Employee, Office, RosterAssignment
from app.phase6.summary_roster import roster_coverage
from app.roster import relief_api
from app.roster.service import sync_roster_attendance
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account
from tests.test_roster_api import _post_payload


@pytest.mark.parametrize("hour", [13, 11])
def test_one_slot_separate_work_intervals(client, seed, employee, monkeypatch, hour):
    site = UUID(employee["office_id"])
    a = UUID(employee["employee_id"])
    b = _employee_with_account(
        client, seed, number="RELIEF-02", roles=["employee"], office_id=str(site)
    )
    peer = UUID(b["id"])
    admin = auth_headers(client)
    post = UUID(
        client.post("/api/v1/roster/posts", headers=admin, json=_post_payload(str(site))).json()[
            "id"
        ]
    )
    org = seed["org"].id
    zone = ZoneInfo("Asia/Jakarta")

    def at(h):
        # The overlap fixture starts at 22:00. Relief begins after midnight.
        return datetime(2037, 6, 1, h, tzinfo=zone) + timedelta(hours=15 if hour == 11 else 0)

    day = at(7).date()

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return at(14).astimezone(tz)

    monkeypatch.setattr(relief_api, "datetime", Clock)

    async def mark(db, duty, starts, ends=None):
        record = AttendanceRecord(
            organization_id=org,
            office_id=site,
            employee_id=duty.employee_id,
            attendance_type="check_in",
            status="active",
            occurred_at=starts,
            idempotency_key=f"entry-{duty.id}",
            attendance_date=day,
            actual_check_in=starts,
            actual_check_out=ends,
            check_in_status="accepted",
            attendance_status="present",
            service_line_at_entry="security",
            roster_assignment_id=duty.id,
            approval_status="not_required",
        )
        db.add(record)
        await db.flush()
        await sync_roster_attendance(db, record, checked_out=ends is not None)

    async def setup():
        async with AsyncSession(engine) as db, db.begin():
            office = await db.get(Office, site)
            office.timezone = "Asia/Jakarta"
            duty = RosterAssignment(
                organization_id=org,
                office_id=site,
                post_id=post,
                employee_id=a,
                duty_date=day,
                planned_start=at(7),
                planned_end=at(19),
                service_line="security",
                status="assigned",
            )
            collision = RosterAssignment(
                organization_id=org,
                office_id=site,
                post_id=post,
                employee_id=peer,
                duty_date=day,
                planned_start=at(16),
                planned_end=at(18),
                service_line="security",
                status="assigned",
            )
            db.add_all([duty, collision])
            await db.flush()
            await mark(db, duty, at(7), at(12))
            return duty.id, collision.id, duty.attendance_record_id

    outgoing, collision, record = asyncio.run(setup())
    path = f"/api/v1/roster/assignments/{outgoing}"
    body = {
        "planned_start": at(hour).isoformat(),
        "reason": "Pengganti terjadwal",
        "replacement_employee_id": str(peer),
    }

    def create():
        return client.post(path + "/relief", headers=admin, json=body)

    assert client.post(path + "/relief", headers=employee["headers"], json=body).status_code == 403
    assert create().status_code == 409

    async def clear():
        async with AsyncSession(engine) as db, db.begin():
            conflict = await db.get(RosterAssignment, collision)
            conflict.status = "cancelled"

    asyncio.run(clear())
    r = create()
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending"
    assert create().status_code == 409

    def accept(actor):
        return client.post(path + "/handover", headers=actor, json={"action": "accept"})

    assert accept(employee["headers"]).status_code == 403
    assert accept(b["headers"]).status_code == 409
    assert (
        client.post(
            path + "/handover/override", headers=admin, json={"reason": "Belum siap"}
        ).status_code
        == 409
    )
    incoming = UUID(r.json()["incoming_assignment_id"])

    if hour == 13:
        from app.schedules.services import team_workflow

        monkeypatch.setattr(team_workflow, "datetime", Clock)
        reference = {"assignment_id": str(incoming), "office_id": str(site)}
        for field, value in (("replacement_employee_id", a), ("destination_id", post)):
            move = client.post(
                "/api/v1/shift-matrix/team/change",
                headers=admin,
                json={
                    **reference,
                    "expected_employee_id": str(peer),
                    field: str(value),
                    "reason": "Pindah tugas",
                },
            )
            assert move.status_code == 409, move.text
        proposal = client.post(
            "/api/v1/roster/bko/candidates",
            headers=admin,
            json={
                **reference,
                "post_id": str(post),
                "replaces_employee_id": str(peer),
                "duty_date": day.isoformat(),
                "planned_start": at(hour).isoformat(),
                "planned_end": at(19).isoformat(),
            },
        )
        assert proposal.status_code == 409, proposal.text

    async def review():
        async with AsyncSession(engine) as db, db.begin():
            original = await db.get(RosterAssignment, outgoing)
            assert original.attendance_record_id == record and original.planned_end == at(19)
            assert original.employee_id == a and original.status == "checked_out"
            new = await db.get(RosterAssignment, incoming)
            assert new.employee_id == peer and new.source == "relief"
            assert new.duty_date == day
            scope = select(Employee.id).where(Employee.id.in_([a, peer]))

            async def check(moment, state):
                *_, running = await roster_coverage(db, scope, [site], day, day, moment, "security")
                assert len(running) == 1 and running[0]["status"] == state, running

            if hour == 13:
                await check(at(12) + timedelta(minutes=30), "not_checked_in")
            await mark(db, new, at(hour))
            await db.flush()
            await check(at(hour) + timedelta(minutes=30), "present")

    asyncio.run(review())
    assert (
        client.post(
            path + "/handover",
            headers=b["headers"],
            json={"action": "correct", "notes": "Cek ulang"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            path + "/handover",
            headers=employee["headers"],
            json={"action": "submit", "notes": "Diperiksa"},
        ).status_code
        == 200
    )
    assert accept(b["headers"]).status_code == 200
    data = client.get(path + "/relief", headers=admin).json()
    assert data["status"] == "completed"
    assert data["gap_minutes"] == (60 if hour == 13 else 0)
    assert data["overlap_minutes"] == (60 if hour == 11 else 0)
    assert data["covered_minutes"] == (360 if hour == 13 else 420)
