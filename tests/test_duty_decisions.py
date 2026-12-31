"""Concurrent reviewers must decide a pending attendance record only once."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import get_record
from app.attendance.services.approval_service import review_record
from app.core.exceptions import ConflictError
from app.models.entities import (
    AttendanceApproval,
    AttendanceAuditLog,
    AttendanceRecord,
    RosterAssignment,
    RosterPost,
)
from app.permissions.context import SUPER_ADMIN, RoleGrantInfo, TenantContext
from tests.conftest import engine


def test_competing_decisions_refresh_the_locked_duty(seed, employee):
    org = seed["org"].id
    site = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])
    start = datetime(2026, 5, 4, 15, tzinfo=UTC)
    ctx = TenantContext(
        user=seed["admin"], roles={SUPER_ADMIN}, grants=[RoleGrantInfo(SUPER_ADMIN, org, None)],
    )

    async def exercise():
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(organization_id=org, office_id=site, name="Gate", code="G")
            db.add(post)
            await db.flush()
            duty = RosterAssignment(
                organization_id=org, employee_id=person, office_id=site, post_id=post.id,
                duty_date=start.date(), planned_start=start, planned_end=start + timedelta(hours=8),
            )
            db.add(duty)
            await db.flush()
            record = AttendanceRecord(
                organization_id=org, employee_id=person, office_id=site, roster_assignment_id=duty.id,
                attendance_date=start.date(), attendance_type="check_in", occurred_at=start, received_at=start,
                actual_check_in=start, check_in_status="pending_review", attendance_status="pending_review",
                approval_status="pending", status="pending_review", idempotency_key="competing-decisions",
            )
            db.add(record)
            await db.flush()
            record_id, duty_id = record.id, duty.id

        ready = asyncio.Barrier(2)

        async def decide(approve):
            try:
                async with AsyncSession(engine) as db, db.begin():
                    # Both transactions keep the same pending version in their identity maps.
                    seen = await get_record(db, ctx, record_id)
                    assert seen.approval_status == "pending"
                    await asyncio.wait_for(ready.wait(), timeout=5)
                    await review_record(db, ctx, record_id=seen.id, approve=approve, comments="Synthetic review")
                return "approved" if approve else "rejected"
            except ConflictError as error:
                assert error.status_code == 409
                return "conflict"

        outcomes = await asyncio.gather(decide(True), decide(False))
        assert outcomes.count("conflict") == 1, outcomes
        winner = next(result for result in outcomes if result != "conflict")
        async with AsyncSession(engine) as db:
            saved = await db.get(AttendanceRecord, record_id)
            assert saved.approval_status == winner
            assert (saved.roster_assignment_id, saved.attendance_date, saved.actual_check_in) == (
                duty_id, start.date(), start,
            )
            approval = (await db.scalars(select(AttendanceApproval).where(
                AttendanceApproval.attendance_record_id == record_id,
            ))).one()
            assert approval.decision == winner
            audit = (await db.scalars(select(AttendanceAuditLog).where(
                AttendanceAuditLog.attendance_record_id == record_id,
                AttendanceAuditLog.action == "attendance.reviewed",
            ))).one()
            assert audit.after_data["approval_id"] == str(approval.id)

    asyncio.run(exercise())
