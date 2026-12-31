from datetime import date, datetime, time, timedelta
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api.v1.endpoints.placements import Context, Database
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import (
    AccessReport,
    AuditLog,
    BkoAssignment,
    Employee,
    EmploymentExit,
    Organization,
    RosterAssignment,
    RosterPost,
    User,
    utcnow,
)
from app.repositories import tenant
from app.roster.schemas import BkoAssignmentCreate
from app.roster.service import create_bko
from app.schemas.employee import EmployeeUpdate
from app.services import (
    employee_identity,
    employee_service,
)
from app.services import employment_access as access
from app.services import employment_review as review
from app.services.audit_service import log_audit
from app.services.independent_review import account_review
from app.services.placement_service import authorized as placement_authorized
from app.services.placement_service import locations
from app.services.role_scope import protect_super_admin

router = APIRouter(prefix="/employees/{employee_id}/employment", tags=["Employees"])


async def authorized(db, ctx, employee_id):
    if ctx.is_super_admin:
        raise ForbiddenError("Gunakan akun HR organisasi untuk data kepegawaian")
    return await placement_authorized(db, ctx, employee_id)


class Schedule(BaseModel, extra="forbid"):
    effective_on: date


class Replacement(BaseModel, extra="forbid"):
    replacement_id: UUID
    assignment_id: UUID | None = None


async def audit(db, ctx, person, job):
    await log_audit(
        db,
        ctx,
        organization_id=person.organization_id,
        resource_type="employee",
        resource_id=person.id,
        action="employee.exit_" + job.state,
        after={"exit": str(job.id), "effective_at": job.effective_at.isoformat()},
    )
    await db.commit()
    return {"state": job.state}


class Verification(BaseModel, extra="forbid"):
    version: dict
    verified: bool


async def version(db, person, period):
    return {
        "period": period,
        "profile": person.updated_at.isoformat(),
        "sites": await locations(db, person),
    }


@router.post("/verify")
async def verify(employee_id: UUID, body: Verification, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    if person.user_id == ctx.user.id:
        raise ForbiddenError("Tidak boleh memeriksa diri sendiri")
    history = await db.scalar(employee_identity.history(person).limit(1))
    current = await version(db, person, history.period if history else 1)
    if current != body.version or person.employment_status in employee_identity.ENDED:
        raise ConflictError("Data berubah. Tinjau ulang.")
    await log_audit(
        db,
        ctx,
        organization_id=person.organization_id,
        resource_type="employee",
        resource_id=person.id,
        action="employee.onboarding_verified",
        after={"version": current, "verified": body.verified},
    )
    await db.commit()
    return {"verified": body.verified}


class ActingManager(BaseModel, extra="forbid"):
    manager_id: UUID
    start: date
    end: date


@router.post("/acting-manager")
async def appoint(employee_id: UUID, body: ActingManager, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    org = await db.get(Organization, person.organization_id)
    zone = local_zone(org.timezone)
    now = utcnow()
    if person.user_id == ctx.user.id or body.manager_id == ctx.employee_id:
        raise ForbiddenError("Tidak dapat mengatur pengawasan sendiri")
    if person.status != "active" or person.employment_status in employee_identity.ENDED:
        raise ValidationError("Pilih karyawan aktif")
    if person.acting_until and person.acting_until > now:
        raise ConflictError("Masih ada pengganti terjadwal")
    if body.start < now.astimezone(zone).date() or body.end < body.start or body.end == date.max:
        raise ValidationError("Periode pengganti tidak valid")
    if body.manager_id in (person.id, person.permanent_manager_id):
        raise ValidationError("Pilih atasan pengganti lain")
    await employee_service._check_manager_chain(db, org.id, person.id, body.manager_id)
    await employee_service._validate_relations(
        db, org.id, department_id=None, position_id=None, manager_id=body.manager_id, office_ids=[]
    )
    await employee_service._validate_manager_assignment(
        db, org.id, body.manager_id, office_ids=await tenant.employee_office_ids(db, person.id)
    )
    person.acting_manager_id = body.manager_id
    person.acting_from = max(datetime.combine(body.start, time.min, tzinfo=zone), now)
    person.acting_until = datetime.combine(body.end + timedelta(days=1), time.min, tzinfo=zone)
    await log_audit(
        db,
        ctx,
        organization_id=org.id,
        action="employee.acting_manager_set",
        resource_type="employee",
        resource_id=person.id,
        after=body.model_dump(mode="json"),
    )
    await db.commit()
    return {"scheduled": True}


@router.delete("/acting-manager/{manager_id}")
async def release(employee_id: UUID, manager_id: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    if person.user_id == ctx.user.id or manager_id == ctx.employee_id:
        raise ForbiddenError("Tidak dapat mengatur pengawasan sendiri")
    if manager_id != person.acting_manager_id or person.acting_until <= utcnow():
        raise ConflictError("Data pengganti berubah")
    person.acting_manager_id = person.acting_from = person.acting_until = None
    await log_audit(
        db,
        ctx,
        organization_id=person.organization_id,
        action="employee.acting_manager_removed",
        resource_type="employee",
        resource_id=person.id,
        before={"manager_id": str(manager_id)},
    )
    await db.commit()
    return {"scheduled": False}


@router.get("")
async def summary(employee_id: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    org = await db.get(Organization, person.organization_id)
    zone = local_zone(org.timezone)
    day = utcnow().astimezone(zone).date()
    acting = None
    if person.acting_manager_id and person.acting_until > utcnow():
        name = await db.scalar(
            select(Employee.full_name).where(
                Employee.id == person.acting_manager_id, Employee.organization_id == org.id
            )
        )
        acting = {
            "id": person.acting_manager_id,
            "name": name,
            "start": person.acting_from.astimezone(zone).date(),
            "end": person.acting_until.astimezone(zone).date() - timedelta(days=1),
        }
    roles = await access.scopes(db, person)
    jobs = list(
        await db.scalars(
            select(EmploymentExit)
            .where(
                EmploymentExit.employee_id == person.id, EmploymentExit.organization_id == org.id
            )
            .order_by(EmploymentExit.effective_at.desc())
        )
    )
    history = await db.scalar(employee_identity.history(person).limit(1))
    current = await version(db, person, history.period if history else 1)
    last = await db.scalar(
        select(AuditLog)
        .where(
            AuditLog.organization_id == org.id,
            AuditLog.resource_id == person.id,
            AuditLog.action == "employee.onboarding_verified",
        )
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    verified = bool(
        last
        and last.after_data
        and last.after_data.get("version") == current
        and last.after_data.get("verified")
    )
    scheduled = next((j for j in jobs if j.state == "scheduled"), None)
    duties = await review.work(db, person, day)
    future = (
        await review.work(db, person, scheduled.effective_at.astimezone(zone).date())
        if scheduled
        else duties
    )
    tasks = await db.execute(
        select(
            RosterAssignment.id,
            RosterPost.name,
            RosterAssignment.planned_start,
            RosterAssignment.planned_end,
            RosterAssignment.status,
        )
        .join(RosterPost, RosterPost.id == RosterAssignment.post_id)
        .where(
            RosterPost.organization_id == org.id,
            RosterAssignment.organization_id == org.id,
            RosterAssignment.id.in_(future["tugas"]),
        )
        .order_by(RosterAssignment.planned_start)
    )
    labels = [
        {
            "id": key,
            "post": name,
            "start": start.astimezone(zone).strftime("%d/%m/%Y %H:%M"),
            "end": end.astimezone(zone).strftime("%d/%m/%Y %H:%M"),
            "available": status == "assigned" and start > utcnow(),
        }
        for key, name, start, end, status in tasks
    ]
    checks = await review.checklist(db, person, day, duties, roles)
    for label in [
        "Identitas terverifikasi",
        "Dokumen",
        "Kompetensi",
        "Kontrak",
        "Penempatan ditinjau",
    ]:
        checks[label] = True if verified else None
    report = await db.get(AccessReport, (org.id, day))
    return {
        "acting": acting,
        "ended": person.employment_status in employee_identity.ENDED,
        "period": history.period if history else 1,
        "timezone": org.timezone,
        "roles": roles,
        "checks": checks,
        "verified": verified,
        "version": current,
        "findings": next(
            (r["issues"] for r in report.findings if r["user_id"] == str(person.user_id)), []
        )
        if report
        else None,
        "work": future,
        "tasks": labels,
        "exits": [
            {
                "id": j.id,
                "state": j.state,
                "effective_on": j.effective_at.astimezone(zone).date(),
                "owner": j.owner_id,
            }
            for j in jobs
        ],
    }


@router.get("/report")
async def report(employee_id: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    org = await db.get(Organization, person.organization_id)
    day = utcnow().astimezone(local_zone(org.timezone)).date()
    row = await db.get(AccessReport, (org.id, day))
    if not row:
        return {"day": day, "findings": None}
    names = dict(
        (
            await db.execute(
                select(User.id, User.full_name).where(
                    User.organization_id == org.id,
                    User.id.in_([UUID(i["user_id"]) for i in row.findings]),
                )
            )
        ).all()
    )
    return {
        "day": day,
        "findings": [
            dict(**i, name=names[UUID(i["user_id"])])
            for i in row.findings
            if UUID(i["user_id"]) in names
        ],
    }


@router.post("/exit")
async def schedule(employee_id: UUID, body: Schedule, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    if person.employment_status in employee_identity.ENDED or await db.scalar(
        access.scheduled(person)
    ):
        raise ConflictError("Periode sudah berakhir atau ada penghentian terjadwal")
    if person.user_id == ctx.user.id:
        raise ForbiddenError("Tidak dapat menjadwalkan diri sendiri")
    org = await db.get(Organization, person.organization_id)
    instant = datetime.combine(body.effective_on, time.min, tzinfo=local_zone(org.timezone))
    if instant <= utcnow():
        raise ValidationError("Pilih tanggal mendatang. Gunakan status untuk berhenti sekarang.")
    if person.user_id:
        user = await db.get(User, person.user_id, with_for_update=True)
        if user.organization_id != org.id:
            raise ForbiddenError("Organisasi tidak sesuai")
        if await protect_super_admin(db, ctx, user, removing_access=True):
            raise ConflictError("Alihkan peran Super Admin sebelum menjadwalkan penghentian")
        await account_review(db, ctx, user, "Jadwal penghentian", instant.isoformat())
    job = EmploymentExit(
        organization_id=org.id,
        employee_id=person.id,
        actor_id=ctx.user.id,
        effective_at=instant,
        state="scheduled",
    )
    db.add(job)
    await db.flush()
    return await audit(db, ctx, person, job)


@router.delete("/exit/{key}")
async def cancel(employee_id: UUID, key: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    job = await db.scalar(
        access.scheduled(person).where(EmploymentExit.id == key).with_for_update()
    )
    if not job or job.effective_at <= utcnow():
        raise ConflictError("Jadwal tidak dapat dibatalkan")
    if person.user_id == ctx.user.id:
        raise ForbiddenError("Tidak dapat membatalkan penghentian sendiri")
    job.state = "cancelled"
    return await audit(db, ctx, person, job)


@router.post("/handover/{key}")
async def handover(
    employee_id: UUID, key: UUID, body: Replacement, request: Request, ctx: Context, db: Database
):
    person = await authorized(db, ctx, employee_id)
    org = person.organization_id
    job = await db.scalar(
        select(EmploymentExit)
        .where(
            EmploymentExit.employee_id == person.id,
            EmploymentExit.organization_id == org,
            EmploymentExit.id == key,
            EmploymentExit.state == "handover",
        )
        .with_for_update()
    )
    latest = await db.scalar(
        select(EmploymentExit.id)
        .where(
            EmploymentExit.employee_id == person.id,
            EmploymentExit.organization_id == org,
            EmploymentExit.state == "handover",
        )
        .order_by(EmploymentExit.effective_at.desc())
        .limit(1)
    )
    if not job or latest != key or person.employment_status not in employee_identity.ENDED:
        raise ConflictError("Serah terima tidak tersedia")
    other = await db.scalar(
        select(Employee)
        .where(
            Employee.id == body.replacement_id,
            Employee.organization_id == org,
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
        )
        .with_for_update()
    )
    if not other or other.id == person.id:
        raise ValidationError("Pilih pengganti aktif dalam organisasi ini")
    if body.assignment_id:
        task = await db.scalar(
            select(RosterAssignment)
            .where(
                RosterAssignment.id == body.assignment_id,
                RosterAssignment.employee_id == person.id,
                RosterAssignment.organization_id == org,
                RosterAssignment.status == "assigned",
                RosterAssignment.planned_start >= job.effective_at,
                RosterAssignment.planned_start > utcnow(),
            )
            .with_for_update()
        )
        if not task or task.service_line != other.service_line:
            raise ConflictError("Tugas atau layanan pengganti tidak sesuai")
        if task.bko_assignment_id:
            old = await db.scalar(
                select(BkoAssignment)
                .where(
                    BkoAssignment.id == task.bko_assignment_id,
                    BkoAssignment.organization_id == org,
                    BkoAssignment.replacement_employee_id == person.id,
                    BkoAssignment.status == "active",
                )
                .with_for_update()
            )
            if not old:
                raise ConflictError("BKO telah berubah")
            old.status = "cancelled"
        await create_bko(
            db,
            ctx,
            BkoAssignmentCreate(
                office_id=task.office_id,
                post_id=task.post_id,
                replacement_employee_id=other.id,
                replaces_employee_id=person.id,
                shift_id=task.shift_id,
                duty_date=task.duty_date,
                planned_start=task.planned_start,
                planned_end=task.planned_end,
                reason="Serah terima akhir masa kerja",
                idempotency_key=f"exit-{key}-{task.id}",
            ),
            request,
        )
    else:
        from app.core.device_sessions import eligible_users

        if not await db.scalar(
            eligible_users().where(User.id == other.user_id, User.organization_id == org)
        ):
            raise ValidationError("Akun atasan pengganti tidak aktif")
        reports = list(
            await db.scalars(
                select(Employee.id)
                .where(
                    Employee.permanent_manager_id == person.id,
                    Employee.organization_id == org,
                    Employee.deleted_at.is_(None),
                )
                .order_by(Employee.id)
                .with_for_update()
            )
        )
        if not reports or other.id in reports:
            raise ConflictError("Pilih atasan pengganti di luar tim ini")
        for uid in reports:
            await employee_service.update(
                db, ctx, uid, EmployeeUpdate(manager_id=other.id), request
            )
    job.owner_id = ctx.user.id
    await log_audit(
        db,
        ctx,
        organization_id=org,
        resource_type="employee",
        resource_id=person.id,
        action="employee.handover",
        after={"replacement": str(other.id), "task": str(body.assignment_id), "exit": str(key)},
    )
    await db.commit()
    return {"state": "transferred"}
