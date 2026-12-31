from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from io import StringIO
from uuid import UUID
import csv

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import AttendanceRecord, BillingRun, BkoAssignment, Employee, LeaveAbsence, Office
from app.permissions.context import CLIENT_VIEWER, TenantContext
from app.repositories.base import paginate
from app.services.audit_service import log_audit

BILLING_ROLES = {"super_admin", "hr_admin", "office_admin", "bujp_admin"}
APPROVE_ROLES = {"super_admin", "hr_admin", "bujp_admin"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_period(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise ValidationError("date_to must not precede date_from")
    if (date_to - date_from).days > 92:
        raise ValidationError("Billing period cannot exceed 93 days")


def _assert_billing_scope(ctx: TenantContext, organization_id: UUID, office_id: UUID | None, *, read_only: bool = False) -> None:
    ctx.assert_org_access(organization_id)
    if CLIENT_VIEWER in ctx.roles and not ctx.is_super_admin:
        if not read_only:
            ctx.assert_read_only()
            raise ForbiddenError("Read-only client access cannot manage billing")
        allowed = {g.office_id for g in ctx.grants if g.name == CLIENT_VIEWER and g.office_id} or set(ctx.employee_office_ids)
        if not allowed or (office_id and office_id not in allowed):
            raise ForbiddenError("Office scope required")
        return
    if not (ctx.is_super_admin or ctx.roles & BILLING_ROLES):
        raise ForbiddenError("Billing access required")
    if office_id and not ctx.can_access_office(organization_id, office_id):
        raise ForbiddenError("Office scope required")


def _absence_bucket(leave_type: str | None) -> str:
    t = (leave_type or "").lower()
    if "sick" in t or "sakit" in t:
        return "sick"
    if "izin" in t or "permit" in t:
        return "izin"
    return "alpha"


async def _compute_rows(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    organization_id: UUID,
    period_start: date,
    period_end: date,
    office_id: UUID | None,
    service_line: str | None,
) -> tuple[dict, list[dict], dict]:
    _validate_period(period_start, period_end)
    _assert_billing_scope(ctx, organization_id, office_id, read_only=False)

    office_stmt = select(Office).where(Office.organization_id == organization_id, Office.deleted_at.is_(None))
    if office_id:
        office_stmt = office_stmt.where(Office.id == office_id)
    offices = list((await db.scalars(office_stmt.order_by(Office.name.asc()))).all())
    if not offices:
        return {"scheduled": 0, "present": 0, "bko": 0, "alpha": 0, "sick": 0, "izin": 0, "regular_hours": 0.0, "overtime_hours": 0.0, "sla_pct": 0.0}, [], {"organization_id": str(organization_id)}
    office_ids = [o.id for o in offices]
    for oid in office_ids:
        if not ctx.can_access_office(organization_id, oid):
            raise ForbiddenError("Office scope required")

    # Scheduled/present from attendance records in period.
    rec_stmt = (
        select(
            AttendanceRecord.office_id,
            func.count().label("total"),
            func.coalesce(func.sum(case((AttendanceRecord.attendance_status.in_(["present", "late"]), 1), else_=0)), 0).label("present"),
            func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "rejected", 1), else_=0)), 0).label("rejected"),
            func.coalesce(func.sum(AttendanceRecord.actual_work_minutes), 0).label("work_minutes"),
            func.coalesce(func.sum(AttendanceRecord.overtime_minutes), 0).label("overtime_minutes"),
        )
        .where(
            AttendanceRecord.organization_id == organization_id,
            AttendanceRecord.office_id.in_(office_ids),
            AttendanceRecord.attendance_date >= period_start,
            AttendanceRecord.attendance_date <= period_end,
        )
        .group_by(AttendanceRecord.office_id)
    )
    rec_by_office = {row.office_id: row for row in (await db.execute(rec_stmt)).all()}

    # BKO assignments in period.
    bko_stmt = (
        select(BkoAssignment.office_id, func.count().label("bko"))
        .where(
            BkoAssignment.organization_id == organization_id,
            BkoAssignment.office_id.in_(office_ids),
            BkoAssignment.duty_date >= period_start,
            BkoAssignment.duty_date <= period_end,
            BkoAssignment.status == "active",
        )
        .group_by(BkoAssignment.office_id)
    )
    bko_by_office = {row.office_id: int(row.bko or 0) for row in (await db.execute(bko_stmt)).all()}

    # Leave buckets by office through employee primary office assignment. Conservative approximation.
    from app.models.entities import EmployeeOffice
    leave_stmt = (
        select(EmployeeOffice.office_id, LeaveAbsence.leave_type, func.count().label("cnt"))
        .join(Employee, Employee.id == LeaveAbsence.employee_id)
        .join(EmployeeOffice, and_(EmployeeOffice.employee_id == Employee.id, EmployeeOffice.is_primary.is_(True)))
        .where(
            LeaveAbsence.organization_id == organization_id,
            LeaveAbsence.status == "approved",
            LeaveAbsence.start_date <= period_end,
            LeaveAbsence.end_date >= period_start,
            EmployeeOffice.office_id.in_(office_ids),
        )
        .group_by(EmployeeOffice.office_id, LeaveAbsence.leave_type)
    )
    leave_by_office: dict[UUID, dict[str, int]] = defaultdict(lambda: {"alpha": 0, "sick": 0, "izin": 0})
    for row in (await db.execute(leave_stmt)).all():
        if row.office_id:
            leave_by_office[row.office_id][_absence_bucket(row.leave_type)] += int(row.cnt or 0)

    # Alpha from missing expected weekdays without attendance/approved leave. Conservative approximation.
    alpha_by_office: dict[UUID, int] = defaultdict(int)
    for office in offices:
        # count active employees assigned to office
        emp_ids = list((await db.scalars(
            select(Employee.id)
            .join(EmployeeOffice, and_(EmployeeOffice.employee_id == Employee.id, EmployeeOffice.office_id == office.id))
            .where(Employee.organization_id == organization_id, Employee.status == "active", Employee.employment_status == "active")
        )).all())
        if not emp_ids:
            continue
        leave_rows = (await db.execute(select(LeaveAbsence.employee_id, LeaveAbsence.start_date, LeaveAbsence.end_date).where(LeaveAbsence.organization_id == organization_id, LeaveAbsence.employee_id.in_(emp_ids), LeaveAbsence.status == "approved", LeaveAbsence.start_date <= period_end, LeaveAbsence.end_date >= period_start))).all()
        leave_map = defaultdict(list)
        for lr in leave_rows:
            leave_map[lr.employee_id].append((lr.start_date, lr.end_date))
        rec_days = (await db.execute(select(AttendanceRecord.employee_id, AttendanceRecord.attendance_date).where(AttendanceRecord.organization_id == organization_id, AttendanceRecord.employee_id.in_(emp_ids), AttendanceRecord.attendance_date >= period_start, AttendanceRecord.attendance_date <= period_end, AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"])))).all()
        present_days = defaultdict(set)
        for rr in rec_days:
            if rr.attendance_date:
                present_days[rr.employee_id].add(rr.attendance_date)
        cur = period_start
        while cur <= period_end:
            if cur.weekday() < 5:
                for eid in emp_ids:
                    on_leave = any(s <= cur <= e for s, e in leave_map.get(eid, []))
                    if not on_leave and cur not in present_days.get(eid, set()):
                        alpha_by_office[office.id] += 1
            cur += timedelta(days=1)

    rows = []
    summary = {"scheduled": 0, "present": 0, "bko": 0, "alpha": 0, "sick": 0, "izin": 0, "regular_hours": 0.0, "overtime_hours": 0.0, "sla_pct": 0.0}
    for office in offices:
        rec = rec_by_office.get(office.id)
        present = int(getattr(rec, "present", 0) or 0)
        work_minutes = int(getattr(rec, "work_minutes", 0) or 0)
        overtime_minutes = int(getattr(rec, "overtime_minutes", 0) or 0)
        leave = leave_by_office.get(office.id, {"alpha": 0, "sick": 0, "izin": 0})
        alpha = int(alpha_by_office.get(office.id, 0))
        # Avoid double-counting alpha where approved leave already exists by trusting leave buckets as explicit and alpha as computed gap.
        sick = int(leave["sick"])
        izin = int(leave["izin"])
        bko = int(bko_by_office.get(office.id, 0))
        scheduled = present + alpha + sick + izin
        if scheduled == 0:
            scheduled = int(getattr(rec, "total", 0) or 0)
        sla_pct = round((present / scheduled) * 100, 1) if scheduled else 0.0
        row = {
            "key": str(office.id),
            "service_line": service_line,
            "office_id": str(office.id),
            "office_name": office.name,
            "label": office.name,
            "subtitle": f"{service_line or 'all services'}",
            "scheduled": scheduled,
            "present": present,
            "bko": bko,
            "alpha": alpha,
            "sick": sick,
            "izin": izin,
            "regular_hours": round(max(work_minutes - overtime_minutes, 0) / 60, 2),
            "overtime_hours": round(overtime_minutes / 60, 2),
            "sla_pct": sla_pct,
            "status": "draft",
        }
        rows.append(row)
        summary["scheduled"] += scheduled
        summary["present"] += present
        summary["bko"] += bko
        summary["alpha"] += alpha
        summary["sick"] += sick
        summary["izin"] += izin
        summary["regular_hours"] += row["regular_hours"]
        summary["overtime_hours"] += row["overtime_hours"]
    summary["regular_hours"] = round(summary["regular_hours"], 2)
    summary["overtime_hours"] = round(summary["overtime_hours"], 2)
    summary["sla_pct"] = round((summary["present"] / summary["scheduled"]) * 100, 1) if summary["scheduled"] else 0.0
    filters = {
        "organization_id": str(organization_id),
        "office_id": str(office_id) if office_id else None,
        "service_line": service_line,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
    }
    return summary, rows, filters


async def create_run(db: AsyncSession, ctx: TenantContext, payload, *, request=None) -> BillingRun:
    organization_id = ctx.organization_id
    _assert_billing_scope(ctx, organization_id, payload.office_id)
    existing = await db.scalar(select(BillingRun).where(BillingRun.organization_id == organization_id, BillingRun.idempotency_key == payload.idempotency_key))
    if existing:
        return existing

    summary, rows, filters = await _compute_rows(
        db, ctx,
        organization_id=organization_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        office_id=payload.office_id,
        service_line=payload.service_line,
    )
    run = BillingRun(
        organization_id=organization_id,
        office_id=payload.office_id,
        service_line=payload.service_line,
        period_start=payload.period_start,
        period_end=payload.period_end,
        status="pending_approval",
        idempotency_key=payload.idempotency_key,
        generated_by=ctx.user.id,
        summary=summary,
        rows=rows,
        filters=filters,
    )
    db.add(run)
    await db.flush()
    await log_audit(db, ctx, action="billing.run_created", resource_type="billing_run", resource_id=run.id, after={"status": run.status, "period_start": str(run.period_start), "period_end": str(run.period_end)}, request=request)
    return run


async def list_runs(db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int, office_id: UUID | None = None) -> tuple[list[BillingRun], int]:
    if CLIENT_VIEWER in ctx.roles and not ctx.is_super_admin:
        allowed = {g.office_id for g in ctx.grants if g.name == CLIENT_VIEWER and g.office_id} or set(ctx.employee_office_ids)
        if not allowed:
            raise ForbiddenError("Office scope required")
        stmt = select(BillingRun).where(BillingRun.organization_id == ctx.organization_id, BillingRun.office_id.in_(allowed), BillingRun.status == "approved").order_by(BillingRun.created_at.desc())
        if office_id:
            if office_id not in allowed:
                raise ForbiddenError("Office scope required")
            stmt = stmt.where(BillingRun.office_id == office_id)
        return await paginate(db, stmt, page, page_size)
    if not (ctx.is_super_admin or ctx.roles & BILLING_ROLES):
        raise ForbiddenError("Billing access required")
    stmt = select(BillingRun).where(BillingRun.organization_id == ctx.organization_id).order_by(BillingRun.created_at.desc())
    if office_id:
        if not ctx.can_access_office(ctx.organization_id, office_id):
            raise ForbiddenError("Office scope required")
        stmt = stmt.where(BillingRun.office_id == office_id)
    return await paginate(db, stmt, page, page_size)


async def get_run(db: AsyncSession, ctx: TenantContext, run_id: UUID) -> BillingRun:
    run = await db.get(BillingRun, run_id)
    if run is None or not ctx.can_access_organization(run.organization_id):
        raise NotFoundError("Billing run not found")
    read_only = CLIENT_VIEWER in ctx.roles and not ctx.is_super_admin
    _assert_billing_scope(ctx, run.organization_id, run.office_id, read_only=read_only)
    if read_only and run.status != "approved":
        raise NotFoundError("Billing run not found")
    return run


async def decide_run(db: AsyncSession, ctx: TenantContext, run_id: UUID, *, approve: bool, note: str | None, request=None) -> BillingRun:
    run = await get_run(db, ctx, run_id)
    if CLIENT_VIEWER in ctx.roles and not ctx.is_super_admin:
        raise ForbiddenError("Read-only access")
    if not (ctx.is_super_admin or ctx.roles & APPROVE_ROLES):
        raise ForbiddenError("Billing approval permission required")
    await db.refresh(run, with_for_update=True)
    if run.generated_by == ctx.user.id:
        raise ForbiddenError("Pembuat tagihan tidak dapat memutuskan tagihannya sendiri")
    if run.status != "pending_approval":
        raise ConflictError("Billing run is not pending approval")
    before = {"status": run.status}
    now = _now()
    if approve:
        from app.phase6.reconciliation import differences
        from app.services.independent_review import require_review

        sites = select(Office).where(Office.organization_id == run.organization_id, Office.deleted_at.is_(None))
        if run.office_id:
            sites = sites.where(Office.id == run.office_id)
        offices = list(await db.scalars(sites.order_by(Office.id).with_for_update()))
        if not offices or any(not ctx.can_access_office(run.organization_id, office.id) for office in offices):
            raise ForbiddenError("Lokasi penagihan tidak tersedia")
        for office in offices:
            issues = await differences(db, office, run.period_start, run.period_end)
            blocked = sorted({i["message"] for i in issues if "billing" in i["targets"]})
            if blocked:
                raise ConflictError(" · ".join(blocked))
        summary, rows, _ = await _compute_rows(
            db, ctx, organization_id=run.organization_id, period_start=run.period_start,
            period_end=run.period_end, office_id=run.office_id, service_line=run.service_line,
        )
        if summary != run.summary or rows != run.rows:
            raise ConflictError("Data kehadiran berubah. Buat ulang draf tagihan.")
        await require_review(db, ctx, "Finalisasi tagihan", run.id,
                             [run.generated_by, run.updated_at, run.rows, run.summary, note],
                             f"{run.period_start} – {run.period_end} · {len(run.rows)} baris",
                             org=run.organization_id)
        run.status = "approved"
        run.approved_by = ctx.user.id
        run.approved_at = now
    else:
        run.status = "rejected"
        run.rejected_by = ctx.user.id
        run.rejected_at = now
    run.decision_note = note
    await log_audit(db, ctx, action="billing.run_approved" if approve else "billing.run_rejected", resource_type="billing_run", resource_id=run.id, before=before, after={"status": run.status}, request=request)
    await db.flush()
    return run


async def export_run_csv(db: AsyncSession, ctx: TenantContext, run_id: UUID, *, request=None) -> tuple[BillingRun, str]:
    run = await get_run(db, ctx, run_id)
    if CLIENT_VIEWER in ctx.roles and not ctx.is_super_admin and run.status != "approved":
        raise ForbiddenError("Billing export access required")
    if not (ctx.is_super_admin or ctx.roles & BILLING_ROLES or CLIENT_VIEWER in ctx.roles):
        raise ForbiddenError("Billing export access required")
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["period_start", "period_end", "office", "service_line", "scheduled", "present", "bko", "alpha", "sick", "izin", "regular_hours", "overtime_hours", "sla_pct", "status"])
    for row in run.rows or []:
        writer.writerow([run.period_start, run.period_end, row.get("office_name"), row.get("service_line"), row.get("scheduled"), row.get("present"), row.get("bko"), row.get("alpha"), row.get("sick"), row.get("izin"), row.get("regular_hours"), row.get("overtime_hours"), row.get("sla_pct"), run.status])
    await log_audit(db, ctx, action="billing.run_exported", resource_type="billing_run", resource_id=run.id, after={"status": run.status, "format": "csv"}, request=request)
    return run, buf.getvalue()
