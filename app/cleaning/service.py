from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.biometrics.services._common import require_self_employee
from app.models.entities import (
    AttendanceRecord,
    CleaningActivity,
    CleaningArea,
    CleaningAreaAssignment,
    CleaningPackageMember,
    CommandNotification,
    Employee,
    EmployeeOffice,
    Office,
    RosterAssignment,
    Shift,
)
from app.services.media_object_keys import server_photo_key
from app.backups.receipts import fingerprint
from app.services.photo_storage import decode_photo_base64, store_photo
from app.services.sync_media_service import verify_direct_upload
from app.permissions.context import (
    BUJP_ADMIN,
    HR_ADMIN,
    KORLAP,
    OFFICE_ADMIN,
    SUPER_ADMIN,
    SUPERVISOR,
    SQUAD_LEADER,
    TenantContext,
)
from app.cleaning.inspection_state import inspection_status, latest_decision
from app.schedules.services.shift_matrix_service import can_decide_exceptions
from app.cleaning.schemas import (
    CleaningAreaAssignmentCreate,
    CleaningAreaCreate,
    CleaningAreaUpdate,
    CleaningChecklistSubmission,
    CleaningPhotoSubmission,
    CleaningInspectionCreate,
    CleaningIssueCreate,
    CleaningIssueUpdate,
    CleaningLocationIssueCreate,
    CleaningMaterialNote,
)
from app.services.audit_service import log_audit
from app.repositories.tenant import primary_office_id

MANAGE_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}
TEAM_ROLES = {SUPERVISOR, SQUAD_LEADER, KORLAP, BUJP_ADMIN}
ASSIGNMENT_STATUSES = {"assigned", "checked_in", "checked_out", "completed"}
SCHEDULABLE_STATUSES = {"assigned", "checked_in"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _can_manage_office(ctx: TenantContext, organization_id: UUID, office_id: UUID) -> bool:
    return bool(ctx.roles & MANAGE_ROLES) and ctx.can_manage_office(
        organization_id, office_id
    )


async def _get_office(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await db.scalar(
        select(Office).where(Office.id == office_id, Office.deleted_at.is_(None))
    )
    if office is None or office.status != "active":
        raise NotFoundError("Site not found")
    ctx.assert_org_access(office.organization_id)
    if not ctx.can_access_office(office.organization_id, office.id):
        raise ForbiddenError("Site scope required")
    return office


async def _validate_hierarchy(db, office, payload):
    await db.scalar(select(Office.id).where(Office.id == office.id).with_for_update())
    if payload.is_floor and (payload.parent_area_id or payload.checklist_items):
        raise ValidationError("Lantai induk tidak memiliki induk lain atau checklist.")
    if payload.parent_area_id:
        parent = await db.get(CleaningArea, payload.parent_area_id)
        if not parent or not parent.is_floor or parent.status != "active" or parent.office_id != office.id:
            raise ValidationError("Pilih lantai aktif di lokasi yang sama.")


def package_rosters(assignment_id):
    return select(CleaningPackageMember.roster_id).where(CleaningPackageMember.assignment_id == assignment_id)


def package_member_filter(employee_id):
    member_roster = aliased(RosterAssignment)
    return select(member_roster.id).join(CleaningPackageMember, CleaningPackageMember.roster_id == member_roster.id).where(
        CleaningPackageMember.assignment_id == CleaningAreaAssignment.id, member_roster.employee_id == employee_id,
        member_roster.organization_id == CleaningAreaAssignment.organization_id,
        member_roster.office_id == CleaningAreaAssignment.office_id,
        member_roster.status.in_(ASSIGNMENT_STATUSES),
    ).exists()


async def package_details(db, rows):
    assignments = {assignment.id: assignment for assignment, _area in rows}
    floors = {area.id: area.name for area in await db.scalars(select(CleaningArea).where(
        CleaningArea.id.in_({area.parent_area_id for _, area in rows if area.parent_area_id}),
    ))}
    members = {}
    found = await db.execute(select(CleaningPackageMember.assignment_id, RosterAssignment.id,
        Employee.id, Employee.full_name).join(RosterAssignment, RosterAssignment.id == CleaningPackageMember.roster_id)
        .join(Employee, Employee.id == RosterAssignment.employee_id)
        .where(CleaningPackageMember.assignment_id.in_(assignments)).order_by(Employee.full_name))
    for assignment_id, roster_id, employee_id, name in found:
        members.setdefault(assignment_id, []).append(dict(employee_id=employee_id, name=name,
            is_lead=assignments[assignment_id].roster_assignment_id == roster_id))
    return {assignment.id: dict(members=members.get(assignment.id, []), parent_area_id=area.parent_area_id,
        parent_area_name=floors.get(area.parent_area_id), workers_required=assignment.workers_required,
        inspection_required=assignment.inspection_required) for assignment, area in rows}


async def _check_area_name(db, office, payload, current=None):
    if payload.is_floor:
        return
    if not payload.checklist_items:
        raise ValidationError("Tambahkan minimal satu tugas checklist.")
    # The office lock held by _validate_hierarchy serializes creates and edits.
    parent_id = payload.parent_area_id
    if current and "parent_area_id" not in payload.model_fields_set:
        parent_id = current.parent_area_id
    floor = (await db.get(CleaningArea, parent_id)).name if parent_id else payload.floor_label
    parent = aliased(CleaningArea)
    query = select(CleaningArea.id).outerjoin(parent, parent.id == CleaningArea.parent_area_id).where(
        CleaningArea.organization_id == office.organization_id,
        CleaningArea.office_id == office.id,
        CleaningArea.is_floor.is_(False),
        func.lower(func.trim(CleaningArea.name)) == func.lower(payload.name),
        func.lower(func.trim(func.coalesce(parent.name, CleaningArea.floor_label, ""))) == func.lower(floor or ""),
    )
    if current:
        query = query.where(CleaningArea.id != current.id)
    if await db.scalar(query.limit(1)):
        raise ConflictError("Nama area sudah digunakan di lokasi dan lantai ini.")


async def _ensure_no_open_work(db, area, office):
    tasks = list(await db.scalars(select(CleaningAreaAssignment).where(
        CleaningAreaAssignment.cleaning_area_id == area.id,
        CleaningAreaAssignment.organization_id == office.organization_id,
        CleaningAreaAssignment.status == "active",
        CleaningAreaAssignment.replaced_at.is_(None),
    ).with_for_update()))
    if not tasks:
        return
    activities = {}
    for row in await db.scalars(select(CleaningActivity).where(
        CleaningActivity.area_assignment_id.in_([task.id for task in tasks]),
        CleaningActivity.activity_type.in_(("checklist", "inspection")),
    ).order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc())):
        activities.setdefault(row.area_assignment_id, []).append(row)
    for task in tasks:
        rows = activities.get(task.id, [])
        checklist = next((row for row in rows if row.activity_type == "checklist"), None)
        completed = set(checklist.payload.get("completed_item_codes", [])) if checklist else set()
        required = {item["code"] for item in task.checklist_snapshot if item.get("required", True)}
        review = inspection_status(latest_decision(rows, checklist), required <= completed)
        needs_review = task.inspection_required or (area.is_priority and office.cleaning_priority_hr_review)
        if (not checklist or not required <= completed or review in {"rework", "awaiting_hr"}
                or (needs_review and review != "accepted")):
            raise ConflictError("Area ini masih memiliki pekerjaan aktif. Selesaikan atau batalkan penugasan terlebih dahulu.")


async def create_area(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CleaningAreaCreate,
    request: Request | None = None,
) -> CleaningArea:
    office = await _get_office(db, ctx, payload.office_id)
    if not _can_manage_office(ctx, office.organization_id, office.id):
        raise ForbiddenError("Cleaning area management permission required")
    ctx.assert_read_only()

    await _validate_hierarchy(db, office, payload)
    await _check_area_name(db, office, payload)
    code = payload.code.strip().upper()
    existing = await db.scalar(
        select(CleaningArea.id).where(
            CleaningArea.organization_id == office.organization_id,
            CleaningArea.office_id == office.id,
            CleaningArea.code == code,
        )
    )
    if existing is not None:
        raise ConflictError("Cleaning area code already exists at this site")

    area = CleaningArea(
        organization_id=office.organization_id,
        office_id=office.id,
        code=code,
        name=payload.name.strip(),
        floor_label=payload.floor_label.strip() if payload.floor_label else None,
        parent_area_id=payload.parent_area_id, is_floor=payload.is_floor,
        workers_required=payload.workers_required, inspection_required=payload.inspection_required,
        instruction=payload.instruction.strip() if payload.instruction else None,
        checklist_items=[item.model_dump() for item in payload.checklist_items],
        is_priority=payload.is_priority,
        created_by=ctx.user.id,
    )
    db.add(area)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Cleaning area code already exists at this site") from exc

    await log_audit(
        db,
        ctx,
        action="cleaning.area_created",
        resource_type="cleaning_area",
        resource_id=area.id,
        organization_id=area.organization_id,
        after={"office_id": str(area.office_id), "code": area.code, "is_priority": area.is_priority},
        request=request,
    )
    return area


async def update_area(db, ctx, area_id, payload: CleaningAreaUpdate, request):
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    if not _can_manage_office(ctx, office.organization_id, office.id):
        raise ForbiddenError("Cleaning area management permission required")
    await _validate_hierarchy(db, office, payload)
    if area_id == payload.parent_area_id:
        raise ValidationError("Lantai tidak dapat menjadi induk dirinya sendiri.")
    area = await db.scalar(select(CleaningArea).where(
        CleaningArea.id == area_id, CleaningArea.office_id == office.id,
        CleaningArea.organization_id == office.organization_id,
    ).with_for_update())
    if area is None:
        raise NotFoundError("Area tidak ditemukan dalam lokasi yang dipilih.")
    if area.checklist_version != payload.expected_checklist_version:
        raise ConflictError("Area sudah diubah. Muat ulang sebelum menyimpan.")
    before = {"status": area.status, "checklist_version": area.checklist_version, "checklist_items": area.checklist_items,
              "is_priority": area.is_priority}
    items = [item.model_dump() for item in payload.checklist_items]
    from app.cleaning import standards
    await standards.ensure_contract_items(db, area, items)
    await _check_area_name(db, office, payload, area)
    if payload.status and payload.status != area.status:
        if area.is_floor:
            raise ValidationError("Status hanya berlaku untuk area kerja.")
        if payload.status == "inactive":
            await _ensure_no_open_work(db, area, office)
        area.status = payload.status
    if area.standard_rollout_id and payload.code.upper() != area.code:
        raise ValidationError("Kode area standar hanya dapat diubah lewat versi standar HR.")

    if "is_floor" in payload.model_fields_set and payload.is_floor != area.is_floor:
        raise ValidationError("Jenis lantai atau paket tidak dapat diubah setelah dibuat.")
    for field in ("parent_area_id", "workers_required", "inspection_required"):
        if field in payload.model_fields_set:
            setattr(area, field, getattr(payload, field))
    area.code = payload.code.upper()
    area.name = payload.name
    area.floor_label = payload.floor_label
    area.instruction = payload.instruction
    area.checklist_items = items
    if "is_priority" in payload.model_fields_set:
        area.is_priority = payload.is_priority
    # Increment on every publication so all fields share the same edit token.
    area.checklist_version += 1
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Kode area sudah digunakan pada lokasi ini.") from exc
    await log_audit(db, ctx, action="cleaning.area_published", resource_type="cleaning_area",
                    resource_id=area.id, organization_id=office.organization_id, before=before,
                    after={"status": area.status, "checklist_version": area.checklist_version, "checklist_items": items,
                           "is_priority": area.is_priority}, request=request)
    return area


async def list_areas(
    db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None = None, include_inactive: bool = False
) -> list[CleaningArea]:
    stmt = (
        select(CleaningArea)
        .join(Office, Office.id == CleaningArea.office_id)
        .where(
            Office.organization_id == CleaningArea.organization_id,
            Office.status == "active",
            Office.deleted_at.is_(None),
        )
    )
    if not include_inactive or not ctx.roles & MANAGE_ROLES:
        stmt = stmt.where(CleaningArea.status == "active")
    if office_id is not None:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(
            CleaningArea.organization_id == office.organization_id,
            CleaningArea.office_id == office.id,
        )
    elif ctx.is_super_admin:
        stmt = stmt.where(CleaningArea.organization_id.in_(ctx.organization_ids))
    elif HR_ADMIN in ctx.roles:
        stmt = stmt.where(CleaningArea.organization_id.in_(ctx.organization_ids))
    else:
        allowed_offices = ctx.office_ids or ctx.employee_office_ids
        if not allowed_offices:
            return []
        stmt = stmt.where(
            CleaningArea.organization_id == ctx.organization_id,
            CleaningArea.office_id.in_(allowed_offices),
        )
    return list(
        (
            await db.scalars(
                stmt.order_by(CleaningArea.office_id, CleaningArea.name, CleaningArea.id)
            )
        ).all()
    )


async def create_area_assignment(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CleaningAreaAssignmentCreate,
    request: Request | None = None,
) -> CleaningAreaAssignment:
    area = await db.get(CleaningArea, payload.cleaning_area_id)
    if area is None or area.status != "active":
        raise NotFoundError("Cleaning area not found")
    office = await _get_office(db, ctx, area.office_id)
    if office.organization_id != area.organization_id:
        raise ValidationError("Cleaning area site does not match its organization")
    if not _can_manage_office(ctx, area.organization_id, area.office_id):
        raise ForbiddenError("Cleaning schedule management permission required")
    ctx.assert_read_only()

    await db.scalar(select(Office.id).where(Office.id == office.id).with_for_update())
    from app.cleaning import standards
    await standards.activate_due(db, office)
    await db.refresh(area)
    if area.status != "active":
        raise NotFoundError("Area aktif tidak ditemukan.")
    if area.is_floor or area.parent_area_id or area.workers_required > 1 or area.inspection_required:
        raise ValidationError("Tugaskan paket melalui Shift Ini.")
    roster_assignment = await db.get(RosterAssignment, payload.roster_assignment_id)
    if (
        roster_assignment is None
        or roster_assignment.organization_id != area.organization_id
        or roster_assignment.office_id != area.office_id
        or roster_assignment.service_line != "cleaning"
        or roster_assignment.status not in SCHEDULABLE_STATUSES
    ):
        raise ValidationError("A valid Cleaning roster assignment at this site is required")
    if (
        payload.planned_start < roster_assignment.planned_start
        or payload.planned_end > roster_assignment.planned_end
    ):
        raise ValidationError("Area schedule must fit within its shared roster assignment")

    if await db.scalar(select(CleaningPackageMember.assignment_id)
        .join(CleaningAreaAssignment, CleaningAreaAssignment.id == CleaningPackageMember.assignment_id)
        .where(CleaningPackageMember.roster_id == roster_assignment.id, CleaningAreaAssignment.status == "active",
               CleaningAreaAssignment.planned_start < payload.planned_end,
               CleaningAreaAssignment.planned_end > payload.planned_start).limit(1)):
        raise ConflictError("Jam bertumpuk dengan paket kerja petugas.")

    if payload.supervisor_employee_id is not None:
        supervisor = await db.get(Employee, payload.supervisor_employee_id)
        if (
            supervisor is None
            or supervisor.organization_id != area.organization_id
            or supervisor.status != "active"
            or supervisor.deleted_at is not None
        ):
            raise ValidationError("Supervisor must be an active employee in this organization")
        supervisor_has_site = await db.scalar(
            select(EmployeeOffice.employee_id).where(
                EmployeeOffice.organization_id == area.organization_id,
                EmployeeOffice.office_id == area.office_id,
                EmployeeOffice.employee_id == supervisor.id,
            )
        )
        if supervisor_has_site is None:
            raise ValidationError("Supervisor must be assigned to this site")

    assignment = CleaningAreaAssignment(
        organization_id=area.organization_id,
        office_id=area.office_id,
        cleaning_area_id=area.id,
        roster_assignment_id=roster_assignment.id,
        planned_start=payload.planned_start,
        planned_end=payload.planned_end,
        sequence=payload.sequence,
        standard_rollout_id=area.standard_rollout_id,
        checklist_version=area.checklist_version,
        checklist_snapshot=area.checklist_items,
        supervisor_employee_id=payload.supervisor_employee_id,
        instruction_override=(
            payload.instruction_override.strip()
            if payload.instruction_override
            else None
        ),
        created_by=ctx.user.id,
    )
    db.add(assignment)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Area is already assigned to this roster assignment") from exc

    await log_audit(
        db,
        ctx,
        action="cleaning.area_assignment_created",
        resource_type="cleaning_area_assignment",
        resource_id=assignment.id,
        organization_id=assignment.organization_id,
        after={
            "office_id": str(assignment.office_id),
            "area_id": str(assignment.cleaning_area_id),
            "roster_assignment_id": str(assignment.roster_assignment_id),
            "employee_id": str(roster_assignment.employee_id),
        },
        request=request,
    )
    return assignment


async def _load_area_assignment(db: AsyncSession, assignment_id: UUID):
    supervisor = aliased(Employee)
    row = (
        await db.execute(
            select(
                CleaningAreaAssignment,
                CleaningArea,
                RosterAssignment,
                Office,
                Shift,
                supervisor,
            )
            .join(
                CleaningArea,
                CleaningArea.id == CleaningAreaAssignment.cleaning_area_id,
            )
            .join(
                RosterAssignment,
                RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id,
            )
            .join(Office, Office.id == CleaningAreaAssignment.office_id)
            .outerjoin(Shift, Shift.id == RosterAssignment.shift_id)
            .outerjoin(
                supervisor,
                supervisor.id == CleaningAreaAssignment.supervisor_employee_id,
            )
            .where(
                CleaningAreaAssignment.id == assignment_id,
                CleaningAreaAssignment.status == "active",
                CleaningArea.status == "active",
                RosterAssignment.service_line == "cleaning",
                RosterAssignment.status.in_(ASSIGNMENT_STATUSES),
                Office.status == "active",
                Office.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        raise NotFoundError("Cleaning area assignment not found")
    return row


async def _authorize_area_assignment(
    db: AsyncSession, ctx: TenantContext, assignment_id: UUID, *,
    allow_manager: bool = True, allow_supervisor: bool = False,
):
    row = await _load_area_assignment(db, assignment_id)
    area_assignment, _area, roster_assignment, _office, _shift, _supervisor = row
    ctx.assert_org_access(area_assignment.organization_id)
    is_assignee = ctx.employee_id == roster_assignment.employee_id or (
        ctx.employee_id is not None and bool(await db.scalar(
            select(package_member_filter(ctx.employee_id)).select_from(CleaningAreaAssignment)
            .where(CleaningAreaAssignment.id == assignment_id)
        ))
    )
    is_manager = allow_manager and _can_manage_office(
        ctx, area_assignment.organization_id, area_assignment.office_id
    )
    is_supervisor = allow_supervisor and await _supervises_assignment(
        db, ctx, area_assignment, roster_assignment,
    )
    if not (is_assignee or is_supervisor) and not ctx.can_access_office(
        area_assignment.organization_id, area_assignment.office_id
    ):
        raise ForbiddenError("Site scope required")
    if not (is_assignee or is_manager or is_supervisor):
        raise ForbiddenError("Cleaning assignment access required")
    return row


def _team_offices(ctx: TenantContext) -> set[UUID] | None:
    grants = [
        grant for grant in ctx.grants
        if grant.name in TEAM_ROLES and grant.organization_id in (None, ctx.organization_id)
    ]
    if not ctx.employee_id or not grants or ctx.is_auditor or ctx.is_client_viewer:
        return None
    offices = {grant.office_id for grant in grants if grant.office_id}
    if any(grant.office_id is None for grant in grants):
        offices |= ctx.employee_office_ids
    return offices


async def _supervises_assignment(db, ctx, area_assignment, roster_assignment) -> bool:
    if (
        area_assignment.organization_id != ctx.organization_id
        or area_assignment.office_id not in (_team_offices(ctx) or set())
        or area_assignment.status != "active"
        or roster_assignment.status not in ASSIGNMENT_STATUSES | {"missed"}
        or roster_assignment.service_line != "cleaning"
        or roster_assignment.employee_id == ctx.employee_id
    ):
        return False
    worker = await db.get(Employee, roster_assignment.employee_id)
    return bool(
        worker and worker.deleted_at is None
        and worker.organization_id == ctx.organization_id
        and (worker.manager_id == ctx.employee_id
             or area_assignment.supervisor_employee_id == ctx.employee_id)
    )


async def list_area_assignments(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    office_id: UUID | None = None,
    duty_date: date | None = None,
) -> list[CleaningAreaAssignment]:
    stmt = (
        select(CleaningAreaAssignment)
        .join(RosterAssignment, RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id)
        .where(
            CleaningAreaAssignment.organization_id == ctx.organization_id,
            CleaningAreaAssignment.status == "active",
            RosterAssignment.service_line == "cleaning",
        )
    )
    if office_id is not None:
        office = await _get_office(db, ctx, office_id)
        if _can_manage_office(ctx, office.organization_id, office.id):
            stmt = stmt.where(CleaningAreaAssignment.office_id == office.id)
        elif ctx.employee_id is not None:
            stmt = stmt.where(
                CleaningAreaAssignment.office_id == office.id,
                RosterAssignment.employee_id == ctx.employee_id,
            )
        else:
            raise ForbiddenError("Cleaning schedule management permission required")
    elif ctx.is_super_admin or HR_ADMIN in ctx.roles:
        pass
    elif ctx.roles & MANAGE_ROLES:
        allowed_offices = ctx.office_ids or ctx.employee_office_ids
        if not allowed_offices:
            return []
        stmt = stmt.where(CleaningAreaAssignment.office_id.in_(allowed_offices))
    elif ctx.employee_id is not None:
        stmt = stmt.where(RosterAssignment.employee_id == ctx.employee_id)
    else:
        return []
    if duty_date is not None:
        stmt = stmt.where(RosterAssignment.duty_date == duty_date)
    return list(
        (
            await db.scalars(
                stmt.order_by(
                    RosterAssignment.duty_date,
                    CleaningAreaAssignment.sequence,
                    CleaningAreaAssignment.planned_start,
                )
            )
        ).all()
    )


async def _create_activity(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    area_assignment_id: UUID,
    activity_type: str,
    payload: dict,
    idempotency_key: str,
    status: str = "submitted",
    request: Request | None = None,
) -> tuple[CleaningActivity, bool]:
    ctx.assert_read_only()
    area_assignment = await db.scalar(select(CleaningAreaAssignment).where(
        CleaningAreaAssignment.id == area_assignment_id
    ).with_for_update().execution_options(populate_existing=True))
    await _authorize_area_assignment(
        db, ctx, area_assignment_id, allow_supervisor=activity_type == "inspection",
    )
    existing = await db.scalar(
        select(CleaningActivity).where(
            CleaningActivity.area_assignment_id == area_assignment_id,
            CleaningActivity.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.actor_user_id != ctx.user.id or existing.activity_type != activity_type or existing.payload != payload:
            raise ConflictError("Idempotency key was already used for another activity")
        return existing, True
    if area_assignment.replaced_at is not None and activity_type != "inspection":
        raise ConflictError("Area sudah dialihkan. Muat ulang daftar tugas.")

    activity = CleaningActivity(
        organization_id=area_assignment.organization_id,
        area_assignment_id=area_assignment_id,
        activity_type=activity_type,
        status=status,
        payload=payload,
        actor_user_id=ctx.user.id,
        idempotency_key=idempotency_key,
        created_at=func.clock_timestamp(),
    )
    db.add(activity)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Cleaning activity was already submitted") from exc

    await log_audit(
        db,
        ctx,
        action=f"cleaning.{activity_type}_submitted",
        resource_type="cleaning_activity",
        resource_id=activity.id,
        organization_id=activity.organization_id,
        after={
            "area_assignment_id": str(activity.area_assignment_id),
            "activity_type": activity.activity_type,
        },
        request=request,
    )
    return activity, False


async def _activity_photo(
    db: AsyncSession,
    *,
    organization_id: UUID,
    area_assignment_id: UUID,
    idempotency_key: str,
    photo_base64: str | None,
    object_key: str | None = None,
    storage_profile_id: UUID | None = None,
    byte_size: int | None = None,
    sha256: str | None = None,
    category: str = "cleaning",
    duty_date: date | None = None,
    phase: str | None = None,
    activity_type: str,
) -> tuple[dict | None, str | None]:
    """Resolve attachment metadata, reusing it for idempotent resubmissions."""
    existing = await db.scalar(
        select(CleaningActivity).where(
            CleaningActivity.area_assignment_id == area_assignment_id,
            CleaningActivity.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        payload = existing.payload or {}
        return payload.get("photo"), payload.get("photo_phase")
    if object_key:
        if (
            not storage_profile_id
            or byte_size is None
            or not sha256
            or duty_date is None
        ):
            raise ValidationError("Direct upload metadata is incomplete")
        try:
            event_uuid = UUID(idempotency_key)
        except ValueError as exc:
            raise ValidationError(
                "idempotency_key must be a UUID for direct uploads"
            ) from exc
        metadata = await verify_direct_upload(
            db, expected_sha256=sha256,
            organization_id=organization_id,
            category=category,
            event_uuid=event_uuid,
            captured_date=duty_date,
            object_key=object_key,
            storage_profile_id=storage_profile_id,
            byte_size=byte_size,
        )
        metadata["sha256"] = sha256
        return metadata, phase
    decoded = decode_photo_base64(photo_base64)
    if decoded is None:
        return None, None
    data, content_type = decoded
    if duty_date is None:
        raise ValidationError("Tanggal penugasan diperlukan untuk menyimpan foto.")
    storage_key = server_photo_key(
        organization_id, category, duty_date,
        identity=(activity_type, str(area_assignment_id), idempotency_key), content_type=content_type,
    )
    metadata = await store_photo(
        db, storage_key=storage_key, data=data, content_type=content_type
    )
    return metadata, phase


async def submit_checklist(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CleaningChecklistSubmission,
    request: Request | None = None,
) -> tuple[CleaningActivity, bool]:
    await db.scalar(select(CleaningAreaAssignment.id).where(
        CleaningAreaAssignment.id == payload.area_assignment_id
    ).with_for_update())
    row = await _authorize_area_assignment(db, ctx, payload.area_assignment_id)
    assignment, area, roster_assignment, *_ = row
    if area.qr_policy and ctx.employee_id != roster_assignment.employee_id:
        await _authorize_area_assignment(db, ctx, assignment.id, allow_manager=False)
    allowed_codes = {item["code"] for item in assignment.checklist_snapshot}
    completed_codes = set(payload.completed_item_codes)
    if len(completed_codes) != len(payload.completed_item_codes):
        raise ValidationError("Checklist item codes must not be repeated")
    if not completed_codes <= allowed_codes:
        raise ValidationError("Checklist contains unknown area items")
    activities = await _inspection_activities(db, assignment.id)
    latest = next((activity for activity in activities if activity.activity_type == "checklist"), None)
    review = latest_decision(activities, latest)
    shared = bool(await db.scalar(package_rosters(assignment.id).limit(1)))
    if shared and (ctx.employee_id is None or not await db.scalar(
        select(package_member_filter(ctx.employee_id)).select_from(CleaningAreaAssignment)
        .where(CleaningAreaAssignment.id == assignment.id)
    )):
        raise ForbiddenError("Checklist paket hanya dapat diisi oleh anggota aktif.")
    submitted_codes = set(completed_codes)
    retry = next((activity for activity in activities if activity.idempotency_key == payload.idempotency_key), None)
    if retry and retry.payload.get("_request_digest") != fingerprint("checklist", payload):
        raise ConflictError("Isi checklist berbeda dari pengiriman pertama.")
    if retry:
        if retry.activity_type != "checklist" or retry.actor_user_id != ctx.user.id or (shared and set(retry.payload.get("submitted_item_codes", ())) != submitted_codes):
            raise ConflictError("Kunci sinkronisasi sudah digunakan untuk pengiriman lain.")
        return retry, True
    from app.cleaning.area_qr import verify
    verification = await verify(db, ctx, assignment, area, payload)
    if review and review.payload["decision"] in ("accepted", "awaiting_hr"):
        raise ConflictError("Checklist telah diterima atau sedang menunggu persetujuan HR.")
    if review and review.payload["decision"] == "rework":
        required = {item["code"] for item in assignment.checklist_snapshot if item.get("required", True)}
        remaining = required | set(review.payload.get("rework_item_codes", ()))
        if not remaining <= completed_codes:
            raise ValidationError("Selesaikan langkah yang diminta sebelum mengirim ulang checklist.")
        requested = set(review.payload.get("rework_photo_phases", ()))
        if requested:
            revised = await db.scalars(select(CleaningActivity).where(
                CleaningActivity.area_assignment_id == assignment.id,
                CleaningActivity.activity_type == "photo",
                CleaningActivity.created_at >= review.created_at,
            ))
            submitted_phases = {item.payload.get("photo_phase") for item in revised
                                if item.payload.get("rework_for") == str(review.id)}
            if not requested <= submitted_phases:
                raise ValidationError("Kirim ulang semua fase foto yang diminta sebelum mengirim checklist.")

    elif shared and latest:
        previous_codes = set(latest.payload.get("completed_item_codes", ()))
        completed_codes |= previous_codes
        if completed_codes == previous_codes and not (payload.note or payload.photo_base64 or payload.photo_object_key):
            return latest, True
    ordered_completed = [
        item["code"] for item in assignment.checklist_snapshot if item["code"] in completed_codes
    ]
    photo, photo_phase = await _activity_photo(
        db,
        organization_id=assignment.organization_id,
        area_assignment_id=payload.area_assignment_id,
        idempotency_key=payload.idempotency_key,
        photo_base64=payload.photo_base64,
        object_key=payload.photo_object_key,
        storage_profile_id=payload.photo_storage_profile_id,
        byte_size=payload.photo_byte_size,
        sha256=payload.photo_sha256,
        category="cleaning",
        duty_date=roster_assignment.duty_date,
        phase=payload.photo_phase,
        activity_type="checklist",
    )
    return await _create_activity(
        db,
        ctx,
        area_assignment_id=payload.area_assignment_id,
        activity_type="checklist",
        payload={
            **verification, "_request_digest": fingerprint("checklist", payload),
            "completed_item_codes": ordered_completed,
            **({"submitted_item_codes": sorted(submitted_codes), "new_item_codes": sorted(
                submitted_codes - set(latest.payload.get("completed_item_codes", ())) if latest and not review else submitted_codes
            )} if shared else {}),
            "note": payload.note.strip() if payload.note else None,
            "photo": photo,
            "photo_phase": photo_phase,
        },
        idempotency_key=payload.idempotency_key,
        request=request,
    )


async def submit_photo(db, ctx, payload: CleaningPhotoSubmission, request=None):
    ctx.assert_read_only()
    if payload.submitted_by != ctx.user.id:
        raise ForbiddenError("Foto harus disinkronkan dari akun yang mengambilnya.")
    await db.scalar(select(CleaningAreaAssignment.id).where(
        CleaningAreaAssignment.id == payload.area_assignment_id
    ).with_for_update())
    assignment, _, roster, *_ = await _authorize_area_assignment(
        db, ctx, payload.area_assignment_id, allow_manager=False,
    )
    if await db.scalar(package_rosters(assignment.id).limit(1)) and not await db.scalar(
        select(package_member_filter(ctx.employee_id)).select_from(CleaningAreaAssignment)
        .where(CleaningAreaAssignment.id == assignment.id)
    ):
        raise ForbiddenError("Foto paket hanya dapat dikirim oleh anggota aktif.")
    existing = await db.scalar(select(CleaningActivity).where(
        CleaningActivity.area_assignment_id == assignment.id,
        CleaningActivity.idempotency_key == payload.idempotency_key,
    ))
    if existing:
        if (existing.activity_type != "photo" or existing.actor_user_id != ctx.user.id
                or existing.payload.get("photo_phase") != payload.photo_phase
                or existing.payload.get("_request_digest") != fingerprint("photo", payload)):
            raise ConflictError("Kunci sinkronisasi sudah digunakan untuk pengiriman lain.")
        return existing, True
    if assignment.replaced_at:
        raise ConflictError("Area sudah dialihkan. Muat ulang daftar tugas.")
    activities = await _inspection_activities(db, assignment.id)
    checklist = next((item for item in activities if item.activity_type == "checklist"), None)
    review = latest_decision(activities, checklist)
    if review and review.payload["decision"] in {"accepted", "awaiting_hr"}:
        raise ConflictError("Checklist telah diterima atau sedang menunggu persetujuan HR.")
    photo, phase = await _activity_photo(
        db, organization_id=assignment.organization_id, area_assignment_id=assignment.id,
        idempotency_key=payload.idempotency_key, photo_base64=payload.photo_base64,
        object_key=payload.photo_object_key, storage_profile_id=payload.photo_storage_profile_id,
        byte_size=payload.photo_byte_size, sha256=payload.photo_sha256, duty_date=roster.duty_date,
        phase=payload.photo_phase, activity_type="checklist",
    )
    return await _create_activity(
        db, ctx, area_assignment_id=assignment.id, activity_type="photo",
        payload={"photo": photo, "photo_phase": phase, "_request_digest": fingerprint("photo", payload),
                 "photo_captured_at": payload.photo_captured_at.isoformat() if payload.photo_captured_at else None,
                 "rework_for": str(review.id) if review else None},
        idempotency_key=payload.idempotency_key, request=request,
    )


async def submit_material_note(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CleaningMaterialNote,
    request: Request | None = None,
) -> tuple[CleaningActivity, bool]:
    return await _create_activity(
        db,
        ctx,
        area_assignment_id=payload.area_assignment_id,
        activity_type="material",
        payload={"note": payload.note.strip()},
        idempotency_key=payload.idempotency_key,
        request=request,
    )


async def report_location_issue(
    db: AsyncSession, ctx: TenantContext, payload: CleaningLocationIssueCreate,
    request: Request | None = None,
) -> UUID:
    ctx.assert_read_only()
    reporter = await require_self_employee(db, ctx)
    if reporter.organization_id != ctx.organization_id or reporter.service_line != "cleaning":
        raise ForbiddenError("Cleaning employee required")

    office_id = await primary_office_id(db, reporter.id)
    if office_id is None and len(ctx.employee_office_ids) == 1:
        office_id = next(iter(ctx.employee_office_ids))
    if office_id is None or office_id not in ctx.employee_office_ids:
        raise ValidationError("Lokasi penempatan belum ditentukan. Hubungi supervisor.")
    office = await _get_office(db, ctx, office_id)
    inserted = await db.scalar(
        insert(CommandNotification).values(
            id=payload.report_id,
            organization_id=reporter.organization_id,
            office_id=office.id,
            notification_type="cleaning_location_issue",
            title="Masalah lokasi Cleaning",
            body=payload.description,
            priority=payload.priority,
            resource_type="cleaning_location_issue",
            resource_id=payload.report_id,
            payload={"reporter_employee_id": str(reporter.id), "reporter_name": reporter.full_name},
        ).on_conflict_do_nothing(index_elements=[CommandNotification.id]).returning(CommandNotification.id)
    )
    if inserted is None:
        existing = await db.get(CommandNotification, payload.report_id)
        if (
            existing is None or existing.notification_type != "cleaning_location_issue"
            or existing.organization_id != reporter.organization_id
            or existing.payload.get("reporter_employee_id") != str(reporter.id)
            or existing.body != payload.description or existing.priority != payload.priority
        ):
            raise ConflictError("Report identifier is already in use")
        return existing.id

    await log_audit(
        db, ctx, action="cleaning.location_issue_reported", resource_type="command_notification",
        resource_id=inserted, organization_id=reporter.organization_id,
        after={"office_id": str(office.id), "priority": payload.priority}, request=request,
    )
    return inserted


async def report_issue(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CleaningIssueCreate,
    request: Request | None = None,
) -> tuple[CleaningActivity, bool]:
    await db.scalar(select(CleaningAreaAssignment.id).where(
        CleaningAreaAssignment.id == payload.area_assignment_id
    ).with_for_update())
    assignment, _area, roster_assignment, *_ = await _authorize_area_assignment(
        db, ctx, payload.area_assignment_id
    )
    previous = await db.scalar(select(CleaningActivity).where(
        CleaningActivity.area_assignment_id == assignment.id,
        CleaningActivity.idempotency_key == payload.idempotency_key,
    ))
    if previous:
        if (previous.actor_user_id != ctx.user.id or previous.activity_type != "issue"
                or previous.payload.get("_request_digest") != fingerprint("issue", payload)):
            raise ConflictError("Isi temuan berbeda dari pengiriman pertama.")
        return previous, True
    photo, _phase = await _activity_photo(
        db,
        organization_id=assignment.organization_id,
        area_assignment_id=payload.area_assignment_id,
        idempotency_key=payload.idempotency_key,
        photo_base64=payload.photo_base64,
        object_key=payload.photo_object_key,
        storage_profile_id=payload.photo_storage_profile_id,
        byte_size=payload.photo_byte_size,
        sha256=payload.photo_sha256,
        category="issue",
        duty_date=roster_assignment.duty_date,
        activity_type="issue",
    )
    return await _create_activity(
        db,
        ctx,
        area_assignment_id=payload.area_assignment_id,
        activity_type="issue",
        payload={
            "_request_digest": fingerprint("issue", payload),
            "title": payload.title.strip(),
            "description": payload.description.strip(),
            "priority": payload.priority,
            "photo": photo,
        },
        idempotency_key=payload.idempotency_key,
        status="open",
        request=request,
    )


async def _inspection_activities(db: AsyncSession, assignment_id: UUID) -> list[CleaningActivity]:
    return list((await db.scalars(select(CleaningActivity).where(
        CleaningActivity.area_assignment_id == assignment_id,
        CleaningActivity.activity_type.in_(("checklist", "inspection")),
    ).order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc()))).all())


async def submit_inspection(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CleaningInspectionCreate,
    request: Request | None = None,
) -> tuple[CleaningActivity, bool]:
    ctx.assert_read_only()
    assignment, area, roster, office, *_ = await _authorize_area_assignment(
        db, ctx, payload.area_assignment_id, allow_supervisor=True,
    )
    if not (_can_manage_office(ctx, assignment.organization_id, assignment.office_id)
            or await _supervises_assignment(db, ctx, assignment, roster)):
        raise ForbiddenError("Cleaning inspection permission required")
    data = {"score": payload.score, "notes": payload.notes}
    await db.refresh(assignment, with_for_update=True)
    if assignment.rubric:
        rubric = assignment.rubric
        if payload.rubric_version != rubric["version"] or payload.failed_codes is None or not payload.decision:
            raise ConflictError("Gunakan versi penilaian tugas terkini dan keputusan per langkah.")
        failed = set(payload.failed_codes)
        if len(failed) != len(payload.failed_codes) or not failed <= rubric["weights"].keys():
            raise ValidationError("Langkah gagal tidak sesuai versi tugas.")
        score = 100 - sum(rubric["weights"][code] for code in failed)
        data.update(score=score, rubric=rubric, failed_codes=sorted(failed))
        if score < rubric["minimum"] or failed.intersection(rubric["critical"]):
            payload = payload.model_copy(update={
                "decision": "rework", "rework_item_codes": sorted(failed | set(payload.rework_item_codes)),
            })
            data["notes"] = payload.notes or "Perbaiki langkah yang gagal menurut standar inspeksi."
    elif payload.failed_codes is not None or payload.rubric_version is not None:
        raise ValidationError("Tugas tidak memiliki penilaian berbobot.")
    if payload.decision:
        checklist_id = str(payload.checklist_activity_id)
        await db.scalar(select(CleaningAreaAssignment.id).where(
            CleaningAreaAssignment.id == assignment.id,
        ).with_for_update())
        activities = await _inspection_activities(db, assignment.id)
        is_hr = can_decide_exceptions(ctx, office)
        if payload.hr_approval and not is_hr:
            raise ForbiddenError("Persetujuan inspeksi ini memerlukan akses HR.")
        codes = payload.rework_item_codes
        known = {item["code"] for item in assignment.checklist_snapshot}
        if not set(codes) <= known:
            raise ValidationError("Langkah perbaikan harus berasal dari checklist tugas ini.")
        retry = next((item for item in activities if item.idempotency_key == payload.idempotency_key), None)
        decision = payload.decision
        if retry is not None:
            previous_decision = retry.payload.get("decision")
            if previous_decision == "awaiting_hr" and decision == "accepted" and not payload.hr_approval:
                decision = "awaiting_hr"
        else:
            latest = next((item for item in activities if item.activity_type == "checklist"), None)
            if latest is None or str(latest.id) != checklist_id:
                raise ConflictError("Checklist berubah. Muat ulang sebelum memeriksa.")
            required = {item["code"] for item in assignment.checklist_snapshot if item.get("required", True)}
            if not required <= set(latest.payload.get("completed_item_codes", [])):
                raise ConflictError("Tugas wajib belum selesai.")
            previous = latest_decision(activities, latest)
            if payload.hr_approval:
                if previous is None or previous.payload["decision"] != "awaiting_hr":
                    raise ConflictError("Checklist ini tidak sedang menunggu keputusan HR.")
                data["approval_for"] = str(previous.id)
            elif previous is not None:
                raise ConflictError("Checklist sudah memiliki keputusan inspeksi.")
            elif decision == "accepted" and area.is_priority and office.cleaning_priority_hr_review and not is_hr:
                decision = "awaiting_hr"
        if retry is not None and payload.hr_approval:
            data["approval_for"] = retry.payload.get("approval_for")
        data.update(decision=decision, checklist_activity_id=checklist_id)
        if codes:
            data["rework_item_codes"] = codes
        if payload.rework_photo_phases:
            data["rework_photo_phases"] = sorted(payload.rework_photo_phases)
    return await _create_activity(
        db, ctx, area_assignment_id=payload.area_assignment_id, activity_type="inspection",
        payload=data, idempotency_key=payload.idempotency_key, request=request,
    )


async def update_issue(
    db: AsyncSession,
    ctx: TenantContext,
    issue_id: UUID,
    payload: CleaningIssueUpdate,
    request: Request | None = None,
) -> CleaningActivity:
    issue = await db.scalar(select(CleaningActivity).where(CleaningActivity.id == issue_id).with_for_update())
    if issue is None or issue.activity_type != "issue":
        raise NotFoundError("Cleaning issue not found")
    area_assignment, _area, roster, _office, _shift, _supervisor = (
        await _authorize_area_assignment(db, ctx, issue.area_assignment_id, allow_supervisor=True)
    )
    if not (_can_manage_office(ctx, area_assignment.organization_id, area_assignment.office_id)
            or await _supervises_assignment(db, ctx, area_assignment, roster)):
        raise ForbiddenError("Cleaning issue management permission required")
    ctx.assert_read_only()
    allowed_transitions = {
        "open": {"acknowledged", "resolved"},
        "acknowledged": {"resolved"},
    }
    if payload.status not in allowed_transitions.get(issue.status, set()):
        raise ValidationError("Invalid cleaning issue status transition")

    before = {"status": issue.status, "resolution_note": issue.resolution_note}
    issue.status = payload.status
    issue.resolution_note = (
        payload.resolution_note.strip() if payload.resolution_note else None
    )
    if payload.status == "resolved":
        issue.resolved_by = ctx.user.id
        issue.resolved_at = _now()
    else:
        issue.payload = {
            **issue.payload,
            "acknowledged_by_name": ctx.user.full_name,
            "acknowledged_by_user_id": str(ctx.user.id),
        }
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="cleaning.issue_updated",
        resource_type="cleaning_activity",
        resource_id=issue.id,
        organization_id=issue.organization_id,
        before=before,
        after={"status": issue.status, "resolution_note": issue.resolution_note},
        request=request,
    )
    return issue


async def list_assignment_activities(
    db: AsyncSession,
    ctx: TenantContext,
    assignment_id: UUID,
    *,
    limit: int = 100,
    request: Request | None = None,
) -> list[CleaningActivity]:
    area_assignment, *_ = await _authorize_area_assignment(db, ctx, assignment_id, allow_supervisor=True)
    activities = list(
        (
            await db.scalars(
                select(CleaningActivity)
                .where(
                    CleaningActivity.organization_id == area_assignment.organization_id,
                    CleaningActivity.area_assignment_id == area_assignment.id,
                )
                .order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc())
                .limit(limit)
            )
        ).all()
    )
    await log_audit(
        db,
        ctx,
        action="cleaning.activities_viewed",
        resource_type="cleaning_area_assignment",
        resource_id=area_assignment.id,
        organization_id=area_assignment.organization_id,
        request=request,
    )
    return activities


async def get_activity(db: AsyncSession, ctx: TenantContext, activity_id: UUID) -> CleaningActivity:
    activity = await db.get(CleaningActivity, activity_id)
    if not activity or activity.organization_id != ctx.organization_id:
        raise NotFoundError("Cleaning activity not found")
    if activity.actor_user_id != ctx.user.id or not isinstance(activity.payload.get("photo"), dict):
        await _authorize_area_assignment(db, ctx, activity.area_assignment_id, allow_supervisor=True)
    return activity


def _team_attendance_status(attendance, roster_status):
    if attendance is None:
        return roster_status, None, None
    if attendance.attendance_status == "rejected" or attendance.approval_status == "rejected":
        return "rejected", None, None
    if attendance.approval_status == "pending" or attendance.attendance_status == "pending_review":
        return "pending_review", attendance.actual_check_in, attendance.actual_check_out
    return ("checked_out" if attendance.actual_check_out else "checked_in",
            attendance.actual_check_in, attendance.actual_check_out)


async def active_duty_date(db: AsyncSession, ctx: TenantContext) -> date | None:
    if not ctx.employee_id:
        return None
    now = _now()
    return await db.scalar(
        select(RosterAssignment.duty_date)
        .join(Office, Office.id == RosterAssignment.office_id)
        .where(
            RosterAssignment.organization_id == ctx.organization_id,
            RosterAssignment.employee_id == ctx.employee_id,
            RosterAssignment.service_line == "cleaning",
            RosterAssignment.status.in_(("assigned", "checked_in")),
            RosterAssignment.planned_start <= now,
            RosterAssignment.planned_end > now,
            Office.organization_id == ctx.organization_id,
            Office.status == "active",
            Office.deleted_at.is_(None),
        )
        .order_by(RosterAssignment.planned_start.desc(), RosterAssignment.id)
        .limit(1)
    )


async def dashboard(
    db: AsyncSession, ctx: TenantContext, *, duty_date: date, team: bool = False,
    include_unrostered: bool = False,
) -> dict:
    if ctx.employee_id is None:
        raise ForbiddenError("Employee context required")

    allowed_team_offices = _team_offices(ctx) if team else set()
    if allowed_team_offices is None:
        raise ForbiddenError("Cleaning team permission required")

    roster_filters = (
        RosterAssignment.organization_id == ctx.organization_id,
        RosterAssignment.service_line == "cleaning",
        RosterAssignment.duty_date == duty_date,
        RosterAssignment.status.in_(ASSIGNMENT_STATUSES | ({"missed"} if team else set())),
        Office.organization_id == ctx.organization_id,
        Office.status == "active",
        Office.deleted_at.is_(None),
    )
    direct_report = Employee.manager_id == ctx.employee_id
    explicitly_supervised = CleaningAreaAssignment.supervisor_employee_id == ctx.employee_id
    team_filters = (
        RosterAssignment.office_id.in_(allowed_team_offices),
        RosterAssignment.employee_id != ctx.employee_id,
        Employee.organization_id == ctx.organization_id,
        Employee.deleted_at.is_(None),
    )
    supervisor = aliased(Employee)
    rows = (
        await db.execute(
            select(
                CleaningAreaAssignment,
                CleaningArea,
                RosterAssignment,
                Office,
                Shift,
                supervisor,
            )
            .join(CleaningArea, CleaningArea.id == CleaningAreaAssignment.cleaning_area_id)
            .join(
                RosterAssignment,
                RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id,
            )
            .join(Office, Office.id == CleaningAreaAssignment.office_id)
            .join(Employee, Employee.id == RosterAssignment.employee_id)
            .outerjoin(Shift, Shift.id == RosterAssignment.shift_id)
            .outerjoin(
                supervisor,
                supervisor.id == CleaningAreaAssignment.supervisor_employee_id,
            )
            .where(
                CleaningAreaAssignment.organization_id == ctx.organization_id,
                CleaningAreaAssignment.status == "active",
                CleaningArea.status == "active",
                *roster_filters,
                *(team_filters if team else (or_(RosterAssignment.employee_id == ctx.employee_id, package_member_filter(ctx.employee_id)),)),
                or_(direct_report, explicitly_supervised) if team else CleaningAreaAssignment.replaced_at.is_(None),
            )
            .order_by(
                CleaningAreaAssignment.sequence,
                CleaningAreaAssignment.planned_start,
                CleaningArea.name,
            )
        )
    ).all()
    area_assignment_ids = [row[0].id for row in rows]
    activity_rows = []
    if area_assignment_ids:
        activity_rows = list(
            (
                await db.scalars(
                    select(CleaningActivity)
                    .where(
                        CleaningActivity.organization_id == ctx.organization_id,
                        CleaningActivity.area_assignment_id.in_(area_assignment_ids),
                    )
                    .order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc())
                )
            ).all()
        )

    activities_by_assignment: dict[UUID, list[CleaningActivity]] = {}
    for activity in activity_rows:
        activities_by_assignment.setdefault(activity.area_assignment_id, []).append(activity)

    details = await package_details(db, [(row[0], row[1]) for row in rows])
    assignment_responses = []
    for area_assignment, area, roster, office, shift, supervisor_employee in rows:
        activities = activities_by_assignment.get(area_assignment.id, [])
        latest_checklist = next(
            (activity for activity in activities if activity.activity_type == "checklist"),
            None,
        )
        completed_codes = (
            set(latest_checklist.payload.get("completed_item_codes", []))
            if latest_checklist
            else set()
        )
        required_codes = {
            item["code"] for item in area_assignment.checklist_snapshot if item.get("required", True)
        }
        open_issues = sum(
            activity.activity_type == "issue"
            and activity.status in {"open", "acknowledged"}
            for activity in activities
        )
        latest_inspection = next(
            (activity for activity in activities if activity.activity_type == "inspection"),
            None,
        )
        decision = latest_decision(activities, latest_checklist)
        score = (
            latest_inspection.payload.get("score")
            if latest_inspection is not None
            else None
        )
        assignment_responses.append(
            {
                "id": area_assignment.id,
                "qr_digest": (area.qr_policy or {}).get("digest"),
                "photos_required": (area.qr_policy or {}).get("photos_required",False),
                **details[area_assignment.id],
                "office_id": office.id, "shift_id": roster.shift_id,
                "roster_assignment_id": roster.id,
                "cleaning_area_id": area.id,
                "area_code": area.code,
                "area_name": area.name,
                "floor_label": area.floor_label,
                "office_name": office.name,
                "duty_date": roster.duty_date,
                "planned_start": roster.planned_start,
                "planned_end": roster.planned_end,
                "area_planned_start": area_assignment.planned_start,
                "area_planned_end": area_assignment.planned_end,
                "shift_name": shift.name if shift else None,
                "supervisor_name": (
                    supervisor_employee.full_name if supervisor_employee else None
                ),
                "instruction": area_assignment.instruction_override or area.instruction,
                "checklist_items": area_assignment.checklist_snapshot,
                "checklist_version": area_assignment.checklist_version,
                "sequence": area_assignment.sequence,
                "replaced_at": area_assignment.replaced_at,
                "replaces_assignment_id": area_assignment.replaces_assignment_id,
                "completed_item_codes": sorted(completed_codes),
                "required_checklist_count": len(required_codes),
                "completed_required_count": len(required_codes & completed_codes),
                "checklist_complete": latest_checklist is not None
                and required_codes <= completed_codes,
                "open_issue_count": open_issues,
                "latest_inspection_score": score,
                "checklist_activity_id": latest_checklist.id if latest_checklist else None,
                "inspection_status": inspection_status(
                    decision, latest_checklist is not None and required_codes <= completed_codes,
                ),
                "inspection_notes": decision.payload.get("notes") if decision else None,
                "rework_item_codes": decision.payload.get("rework_item_codes", []) if decision else [],
            }
        )

    active_responses = [assignment for assignment in assignment_responses if assignment["replaced_at"] is None]
    def package_finished(item):
        return (item["checklist_complete"] and item["inspection_status"] != "rework"
                and (not item["inspection_required"] or item["inspection_status"] == "accepted")
                and len(item["members"] or [None]) >= item["workers_required"])

    completed_area_count = sum(package_finished(item) for item in active_responses)
    floor_progress = []
    if team:
        from collections import defaultdict
        required_by_floor = defaultdict(set)
        grouped = defaultdict(list)
        for area in await db.scalars(select(CleaningArea).where(
            CleaningArea.organization_id == ctx.organization_id,
            CleaningArea.office_id.in_(allowed_team_offices), CleaningArea.status == "active",
            CleaningArea.parent_area_id.is_not(None),
        )):
            required_by_floor[area.parent_area_id].add(area.id)
        for item in active_responses:
            if item["parent_area_id"]:
                grouped[item["parent_area_id"], item["shift_id"]].append(item)
        for (floor_id, shift_id), items in grouped.items():
            completed_ids = {item["cleaning_area_id"] for item in items if package_finished(item)}
            awaiting_review = {item["cleaning_area_id"] for item in items if item["inspection_required"]
                               and item["inspection_status"] in {"pending", "awaiting_hr"}
                               and len(item["members"] or [None]) >= item["workers_required"]}
            completed = len(completed_ids)
            total = len(required_by_floor[floor_id])
            pending = len(completed_ids | awaiting_review) == total and bool(awaiting_review)
            floor_progress.append(dict(floor_id=floor_id, shift_id=shift_id, name=items[0]["parent_area_name"],
                                       office_name=items[0]["office_name"], shift_name=items[0]["shift_name"],
                                       completed=completed, total=total,
                                       status="completed" if completed == total else "pending" if pending else "in_progress"))
    latest_score = next(
        (
            activity.payload.get("score")
            for activity in activity_rows
            if activity.activity_type == "inspection"
        ),
        None,
    )
    team_members = []
    if team:
        visible_roster_ids = {row[2].id for row in rows}
        team_rows = (await db.execute(
            select(RosterAssignment, Employee.full_name, Office.name, Shift.name, AttendanceRecord)
            .join(Employee, Employee.id == RosterAssignment.employee_id)
            .join(Office, Office.id == RosterAssignment.office_id)
            .outerjoin(Shift, Shift.id == RosterAssignment.shift_id)
            .outerjoin(AttendanceRecord, and_(
                AttendanceRecord.id == RosterAssignment.attendance_record_id,
                AttendanceRecord.organization_id == RosterAssignment.organization_id,
                AttendanceRecord.employee_id == RosterAssignment.employee_id,
                AttendanceRecord.office_id == RosterAssignment.office_id,
            ))
            .where(
                *roster_filters, *team_filters,
                or_(direct_report, RosterAssignment.id.in_(visible_roster_ids)),
            )
            .order_by(Office.name, RosterAssignment.planned_start, Employee.full_name)
        )).all()
        # A published schedule or approved attendance can exist without an
        # operational roster row. Keep this lookup limited to direct reports
        # and to the same offices as the supervisor's roster view.
        attendance_rows = (await db.execute(
            select(AttendanceRecord, Employee.full_name, Office.name, Shift.name)
            .join(Employee, Employee.id == AttendanceRecord.employee_id)
            .join(Office, Office.id == AttendanceRecord.office_id)
            .outerjoin(Shift, Shift.id == AttendanceRecord.shift_id)
            .where(
                AttendanceRecord.organization_id == ctx.organization_id,
                AttendanceRecord.office_id.in_(allowed_team_offices),
                AttendanceRecord.attendance_date == duty_date,
                AttendanceRecord.actual_check_in.is_not(None),
                Employee.organization_id == ctx.organization_id,
                Employee.id != ctx.employee_id,
                Employee.deleted_at.is_(None),
                Employee.service_line == "cleaning",
                direct_report,
                Office.organization_id == ctx.organization_id,
                Office.deleted_at.is_(None),
                Office.status == "active",
            )
            .order_by(AttendanceRecord.actual_check_in.desc(), AttendanceRecord.id)
        )).all()
        linked_keys = {(roster.employee_id, roster.office_id, attendance.shift_id)
                       for roster, _, _, _, attendance in team_rows if attendance is not None}
        linked_ids = {row[4].id for row in team_rows if row[4] is not None}
        unlinked = {}
        for row in attendance_rows:
            record = row[0]
            key = (record.employee_id, record.office_id, record.shift_id)
            if record.id not in linked_ids and key not in linked_keys:
                previous = unlinked.get(key)
                if previous is None or (
                    _team_attendance_status(previous[0], None)[0] == "rejected"
                    and _team_attendance_status(record, None)[0] != "rejected"
                ):
                    unlinked[key] = row

        unique_rosters = {}
        for roster, *_ in team_rows:
            key = (roster.employee_id, roster.office_id, roster.shift_id)
            unique_rosters[key] = unique_rosters.get(key, 0) + 1
        for roster, employee_name, office_name, shift_name, attendance in team_rows:
            key = (roster.employee_id, roster.office_id, roster.shift_id)
            if attendance is None and unique_rosters[key] == 1 and key in unlinked:
                attendance = unlinked.pop(key)[0]
            status, check_in, check_out = _team_attendance_status(attendance, roster.status)
            team_members.append({
                "roster_assignment_id": roster.id,
                "employee_id": roster.employee_id,
                "employee_name": employee_name,
                "office_name": office_name,
                "shift_name": shift_name,
                "planned_start": roster.planned_start,
                "planned_end": roster.planned_end,
                "status": status,
                "check_in": check_in,
                "check_out": check_out,
            })
        for record, employee_name, office_name, shift_name in (unlinked.values() if include_unrostered else ()):
            status, check_in, check_out = _team_attendance_status(record, None)
            team_members.append({
                "roster_assignment_id": None,
                "employee_id": record.employee_id,
                "employee_name": employee_name,
                "office_name": office_name,
                "shift_name": shift_name,
                "planned_start": record.scheduled_check_in,
                "planned_end": record.scheduled_check_out,
                "status": status,
                "check_in": check_in,
                "check_out": check_out,
            })
    has_scheduled_roster = bool(team_rows if team else rows)
    if not team and not has_scheduled_roster:
        has_scheduled_roster = (await db.scalar(
            select(RosterAssignment.id).join(Office, Office.id == RosterAssignment.office_id).where(
                *roster_filters, RosterAssignment.employee_id == ctx.employee_id,
            ).limit(1)
        )) is not None
    return {
        "duty_date": duty_date,
        "floor_progress": floor_progress,
        "assignments": assignment_responses,
        "assigned_area_count": len(active_responses),
        "completed_area_count": completed_area_count,
        "open_issue_count": sum(
            assignment["open_issue_count"] for assignment in assignment_responses
        ),
        "latest_inspection_score": latest_score,
        "team_members": team_members,
        "has_scheduled_roster": has_scheduled_roster,
    }


async def report(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    date_from: date,
    date_to: date,
    office_id: UUID | None = None,
    request: Request | None = None,
) -> dict:
    if date_to < date_from or (date_to - date_from).days > 92:
        raise ValidationError("Report range must be between 0 and 92 days")
    if not (
        ctx.is_super_admin
        or ctx.roles & {HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}
    ):
        raise ForbiddenError("Cleaning report permission required")

    stmt = (
        select(CleaningAreaAssignment)
        .join(RosterAssignment, RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id)
        .where(
            CleaningAreaAssignment.organization_id == ctx.organization_id,
            CleaningAreaAssignment.status == "active",
            RosterAssignment.service_line == "cleaning",
            RosterAssignment.duty_date >= date_from,
            RosterAssignment.duty_date <= date_to,
        )
    )
    if office_id is not None:
        await _get_office(db, ctx, office_id)
        if not _can_manage_office(ctx, ctx.organization_id, office_id):
            raise ForbiddenError("Site management scope required")
        stmt = stmt.where(CleaningAreaAssignment.office_id == office_id)
    elif not ctx.is_super_admin and HR_ADMIN not in ctx.roles:
        allowed_offices = ctx.office_ids or ctx.employee_office_ids
        if not allowed_offices:
            raise ForbiddenError("Site scope required")
        stmt = stmt.where(CleaningAreaAssignment.office_id.in_(allowed_offices))

    assignments = list((await db.scalars(stmt)).all())
    assignment_ids = [assignment.id for assignment in assignments]
    activities = []
    if assignment_ids:
        activities = list(
            (
                await db.scalars(
                    select(CleaningActivity).where(
                        CleaningActivity.organization_id == ctx.organization_id,
                        CleaningActivity.area_assignment_id.in_(assignment_ids),
                    )
                )
            ).all()
        )

    checklists_by_assignment: dict[UUID, set[str]] = {}
    latest_inspections: dict[UUID, tuple[datetime, int]] = {}
    for activity in sorted(
        activities,
        key=lambda item: (item.created_at, str(item.id)),
        reverse=True,
    ):
        if activity.activity_type == "checklist":
            checklists_by_assignment.setdefault(
                activity.area_assignment_id,
                set(activity.payload.get("completed_item_codes", [])),
            )
        elif activity.activity_type == "inspection":
            score = activity.payload.get("score")
            if isinstance(score, int):
                current = latest_inspections.get(activity.area_assignment_id)
                if current is None or activity.created_at > current[0]:
                    latest_inspections[activity.area_assignment_id] = (
                        activity.created_at,
                        score,
                    )
    completed_areas = sum(
        assignment.id in checklists_by_assignment
        and {item["code"] for item in assignment.checklist_snapshot if item.get("required", True)}
        <= checklists_by_assignment[assignment.id]
        for assignment in assignments
    )
    issue_activities = [activity for activity in activities if activity.activity_type == "issue"]
    inspection_scores = [score for _, score in latest_inspections.values()]

    result = {
        "date_from": date_from,
        "date_to": date_to,
        "assigned_area_count": len(assignments),
        "completed_area_count": completed_areas,
        "checklist_submissions": sum(
            activity.activity_type == "checklist" for activity in activities
        ),
        "material_notes": sum(
            activity.activity_type == "material" for activity in activities
        ),
        "open_issues": sum(
            activity.status in {"open", "acknowledged"} for activity in issue_activities
        ),
        "resolved_issues": sum(
            activity.status == "resolved" for activity in issue_activities
        ),
        "inspections": len(inspection_scores),
        "average_inspection_score": (
            sum(inspection_scores) / len(inspection_scores) if inspection_scores else None
        ),
    }
    await log_audit(
        db,
        ctx,
        action="cleaning.report_viewed",
        resource_type="cleaning_report",
        organization_id=ctx.organization_id,
        after={
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "office_id": str(office_id) if office_id else None,
        },
        request=request,
    )
    return result
