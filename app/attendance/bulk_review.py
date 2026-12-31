"""Preview and apply shared-incident reviews using the individual review authority."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import get_record
from app.attendance.services import approval_service as approvals
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    AttendanceCorrectionRequest,
    AttendanceRecord,
    AuditLog,
    PhotoReview,
    RosterAssignment,
)
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.periods import require_open
from app.services.audit_service import log_audit

router = APIRouter(prefix="/attendance/approvals/bulk", tags=["Attendance"])
Database = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]


class Choice(BaseModel):
    id: UUID
    review_version: str = Field(min_length=1, max_length=128)


class Batch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    office_id: UUID
    items: list[Choice] = Field(min_length=1, max_length=150)
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=300)
    evidence: str = Field(min_length=3, max_length=200)

    @model_validator(mode="after")
    def distinct(self):
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("Pilih setiap pengajuan satu kali.")
        return self


class Result(BaseModel):
    id: UUID
    status: Literal[
        "eligible", "individual", "changed", "unavailable", "locked", "approved", "rejected"
    ]
    message: str


class Summary(BaseModel):
    preview_id: UUID
    owner: str
    items: list[Result]


async def _individual(db, ctx, record, apply):
    metadata = record.verification_metadata or {}
    if (
        record.assignment_review_required
        or not record.roster_assignment_id
        or not record.attendance_date
        or not record.actual_check_in
        or record.check_in_status != "pending_review"
        or record.check_out_status == "pending_review"
        or record.actual_check_out
        or record.status in {"rejected", "cancelled"}
        or any(
            metadata.get(key)
            for key in ("emergency_request", "late_sync_case", "review_clarification")
        )
    ):
        return True
    duty = await db.get(RosterAssignment, record.roster_assignment_id, with_for_update=apply)
    if (
        not duty
        or duty.organization_id != ctx.organization_id
        or duty.office_id != record.office_id
        or duty.employee_id != record.employee_id
        or duty.duty_date != record.attendance_date
        or duty.status not in {"assigned", "checked_in"}
        or duty.attendance_record_id not in (None, record.id)
    ):
        return True
    codes = await approvals.exception_codes(db, record)
    requires_hr, allowed = approvals.review_permissions(ctx, record, codes)
    if requires_hr or not allowed:
        return True
    if await db.scalar(
        select(PhotoReview.id)
        .where(
            PhotoReview.organization_id == ctx.organization_id,
            PhotoReview.record_id == record.id,
        )
        .limit(1)
    ):
        return True
    return bool(
        await db.scalar(
            select(AttendanceCorrectionRequest.id)
            .where(
                AttendanceCorrectionRequest.organization_id == ctx.organization_id,
                AttendanceCorrectionRequest.attendance_record_id == record.id,
                AttendanceCorrectionRequest.approval_status == "pending",
            )
            .limit(1)
        )
    )


async def _row(db, ctx, batch, item, apply):
    def result(status, message):
        return Result(id=item.id, status=status, message=message)

    try:
        async with db.begin_nested():
            record = await get_record(db, ctx, item.id, for_update=apply)
            await approvals._assert_reviewer_access(db, ctx, record)
            if record.office_id != batch.office_id:
                return result("unavailable", "Lokasi berbeda.")
            if (
                approvals.review_version(record) != item.review_version
                or record.approval_status != "pending"
                or record.attendance_status != "pending_review"
            ):
                return result("changed", "Versi berubah atau sudah diputuskan.")
            if await _individual(db, ctx, record, apply):
                return result(
                    "individual",
                    "Perlu pemeriksaan individual atas identitas, bukti, atau jenis pengajuan.",
                )
            try:
                await require_open(db, record.office_id, record.attendance_date)
            except ConflictError:
                return result("locked", "Periode terkunci.")
            approve = batch.decision == "approve"
            if not apply:
                impact = ("Terlambat" if record.late_minutes else "Hadir") if approve else "Ditolak"
                return result("eligible", f"Setelah keputusan · {impact}")
            await approvals.review_record(
                db,
                ctx,
                record_id=item.id,
                approve=approve,
                expected_version=item.review_version,
                comments=f"{batch.reason}\nReferensi bukti bersama · {batch.evidence}",
            )
            return result("approved", "Disetujui.") if approve else result("rejected", "Ditolak.")
    except (ForbiddenError, NotFoundError):
        return result("unavailable", "Tidak tersedia untuk peninjau ini.")
    except (ConflictError, ValidationError):
        return result("changed", "Data berubah. Periksa pengajuan secara individual.")


def _digest(batch):
    return sha256(batch.model_dump_json().encode()).hexdigest()


@router.post("/preview")
async def preview(batch: Batch, db: Database, ctx: Actor) -> Summary:
    ctx = approvals.reviewer_context(ctx)
    preview_id = uuid4()
    rows = [await _row(db, ctx, batch, item, False) for item in batch.items]
    await log_audit(
        db,
        ctx,
        action="attendance.bulk_preview",
        resource_type="attendance_batch",
        resource_id=preview_id,
        after={"digest": _digest(batch), "rows": [r.model_dump(mode="json") for r in rows]},
    )
    owner = ctx.user.full_name
    await db.commit()
    return Summary(preview_id=preview_id, owner=owner, items=rows)


@router.post("/{preview_id}/execute")
async def execute(preview_id: UUID, batch: Batch, db: Database, ctx: Actor) -> Summary:
    ctx = approvals.reviewer_context(ctx)
    scope = (
        AuditLog.organization_id == ctx.organization_id,
        AuditLog.actor_id == ctx.user.id,
        AuditLog.resource_type == "attendance_batch",
        AuditLog.resource_id == preview_id,
    )
    plan = await db.scalar(
        select(AuditLog)
        .where(*scope, AuditLog.action == "attendance.bulk_preview")
        .with_for_update()
    )
    if not plan:
        raise NotFoundError("Pratinjau tidak tersedia.")
    if (
        plan.after_data["digest"] != _digest(batch)
        or plan.created_at < datetime.now(UTC) - timedelta(minutes=15)
        or await db.scalar(
            select(AuditLog.id).where(*scope, AuditLog.action == "attendance.bulk_executed")
        )
    ):
        raise ConflictError("Pratinjau berubah, kedaluwarsa atau sudah digunakan.")
    rows = {r.id: r for r in map(Result.model_validate, plan.after_data["rows"])}
    # Acquire the full eligible set in order before the first period lock.
    # Otherwise overlapping batches can each hold a row while waiting on the same site.
    await db.execute(
        select(AttendanceRecord.id)
        .where(
            AttendanceRecord.organization_id == ctx.organization_id,
            AttendanceRecord.office_id == batch.office_id,
            AttendanceRecord.id.in_([r.id for r in rows.values() if r.status == "eligible"]),
        )
        .order_by(AttendanceRecord.id)
        .with_for_update()
    )
    for item in sorted(batch.items, key=lambda i: i.id):
        if rows[item.id].status == "eligible":
            rows[item.id] = await _row(db, ctx, batch, item, True)
    result = Summary(preview_id=preview_id, owner=ctx.user.full_name, items=list(rows.values()))
    await log_audit(
        db,
        ctx,
        action="attendance.bulk_executed",
        resource_type="attendance_batch",
        resource_id=preview_id,
        after={
            "decision": batch.decision,
            "digest": _digest(batch),
            "results": [{"id": str(row.id), "status": row.status} for row in rows.values()],
        },
    )
    await db.commit()
    return result
