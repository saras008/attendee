from uuid import UUID

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_today
from app.models.bko_request import BkoRequest
from app.models.entities import (
    AttendanceRecord,
    BkoAssignment,
    CleaningWeekPattern,
    EmployeeDailyShift,
    EmployeeShiftAssignment,
    Office,
    PatrolRouteAssignment,
    PatrolWeeklyPattern,
    PatrolWeeklyPatternRevision,
    RosterAssignment,
    Shift,
    ShiftRotation,
    ShiftRotationAssignment,
    ShiftRotationItem,
    ShiftScheduleWeek,
    ShiftSiteReview,
)
from app.permissions.context import SHIFT_TEMPLATE_READ_ROLES, TenantContext
from app.repositories import base, tenant
from app.schedules import repositories
from app.schedules.schemas import (
    ShiftCreate,
    ShiftRotationCreate,
    ShiftRotationItemCreate,
    ShiftRotationUpdate,
    ShiftUpdate,
)
from app.services._utils import snapshot
from app.services.audit_service import log_audit


def _target_organization_id(ctx: TenantContext, requested: UUID | None) -> UUID:
    if requested is None or requested == ctx.organization_id:
        return ctx.organization_id
    if ctx.can_manage_organization(requested):
        return requested
    raise ForbiddenError("Cross-organization access is not allowed")


def _assert_crosses_midnight(start_time, end_time, crosses_midnight: bool) -> None:
    """crosses_midnight must match the actual start/end times (end <= start)."""
    expected = end_time <= start_time
    if bool(crosses_midnight) != expected:
        raise ValidationError(
            "crosses_midnight must be true when end_time is not after start_time, "
            "and false when end_time is after start_time"
        )


def _span_minutes(start_time, end_time) -> int:
    start = start_time.hour * 60 + start_time.minute
    end = end_time.hour * 60 + end_time.minute
    return (end - start) % (24 * 60) or 24 * 60


def _validate_timing(
    start_time,
    end_time,
    break_duration_minutes: int,
    grace_period_minutes: int,
    inherit_grace: bool,
) -> None:
    span = _span_minutes(start_time, end_time)
    if break_duration_minutes >= span:
        raise ValidationError("Break duration must be shorter than the shift span")
    if not inherit_grace and grace_period_minutes > span:
        raise ValidationError("Grace period cannot exceed the shift span")


def _assert_shift_read(ctx: TenantContext) -> None:
    if not (ctx.roles & SHIFT_TEMPLATE_READ_ROLES):
        raise ForbiddenError("Shift template access is not allowed for this role")


def _status_filter(status: str | None) -> set[str] | None:
    """None defaults to active+inactive (archived hidden); 'all' or a list shows more."""
    if status is None or not status.strip():
        return {"active", "inactive"}
    values = {part.strip().lower() for part in status.split(",") if part.strip()}
    if not values or values & {"all", "semua"}:
        return None
    allowed = {"active", "inactive", "archived"}
    if not values.issubset(allowed):
        raise ValidationError("Invalid shift status filter")
    return values


async def assigned_employee_count_for_shift(db: AsyncSession, shift_id: UUID) -> int:
    today = local_today()
    total = await db.scalar(
        select(func.count(func.distinct(EmployeeShiftAssignment.employee_id))).where(
            EmployeeShiftAssignment.shift_id == shift_id,
            EmployeeShiftAssignment.effective_from <= today,
            EmployeeShiftAssignment.effective_until >= today,
        )
    )
    return int(total or 0)


async def reference_summary(db: AsyncSession, shift: Shift) -> list[dict[str, str | int]]:
    """Operational records that make a template's timing and code immutable."""
    shift_id = str(shift.id)
    organization_id = shift.organization_id

    attendance = int(await db.scalar(
        select(func.count(AttendanceRecord.id)).where(AttendanceRecord.shift_id == shift.id)
    ) or 0)
    schedule = int(await db.scalar(
        select(func.count(EmployeeDailyShift.id)).where(
            EmployeeDailyShift.organization_id == organization_id,
            or_(EmployeeDailyShift.shift_id == shift.id,
                EmployeeDailyShift.additional_shift_ids.contains([shift_id])),
        )
    ) or 0)
    draft_cells = await db.scalars(
        select(ShiftScheduleWeek.draft_cells).where(
            ShiftScheduleWeek.organization_id == organization_id
        )
    )
    for cells in draft_cells:
        if isinstance(cells, dict):
            for days in cells.values():
                if isinstance(days, dict):
                    schedule += sum(
                        1 for value in days.values()
                        if value == shift_id or (isinstance(value, list) and shift_id in value)
                    )
    assignment = int(await db.scalar(
        select(func.count(EmployeeShiftAssignment.id)).where(
            EmployeeShiftAssignment.shift_id == shift.id
        )
    ) or 0)
    rotation = int(await db.scalar(
        select(func.count(ShiftRotationItem.id)).where(ShiftRotationItem.shift_id == shift.id)
    ) or 0)
    roster = int(await db.scalar(
        select(func.count(RosterAssignment.id)).where(RosterAssignment.shift_id == shift.id)
    ) or 0)
    bko = int(await db.scalar(
        select(func.count(BkoAssignment.id)).where(BkoAssignment.shift_id == shift.id)
    ) or 0)
    # An additional BKO has no roster row until the last approver signs.
    bko += int(await db.scalar(
        select(func.count(BkoRequest.id)).where(
            BkoRequest.organization_id == organization_id,
            BkoRequest.office_id == shift.office_id,
            BkoRequest.payload["shift_id"].as_string() == shift_id,
            BkoRequest.bko_id.is_(None), BkoRequest.status != "rejected",
        )
    ) or 0)
    patrol = 0
    for model in (PatrolRouteAssignment, PatrolWeeklyPattern, PatrolWeeklyPatternRevision):
        patrol += int(await db.scalar(
            select(func.count()).select_from(model).where(model.shift_id == shift.id)
        ) or 0)
    cleaning = 0
    patterns = await db.scalars(
        select(CleaningWeekPattern.items).where(
            CleaningWeekPattern.organization_id == organization_id
        )
    )
    for items in patterns:
        if isinstance(items, list):
            cleaning += sum(
                1 for rule in items
                if isinstance(rule, dict) and rule.get("shift_id") and str(rule["shift_id"]) == shift_id
            )
    staffing = 0
    policies = await db.scalars(
        select(Office.scheduling_policy).where(Office.organization_id == organization_id)
    )
    for policy in policies:
        if isinstance(policy, dict):
            targets = policy.get("staffing_targets") or []
            if isinstance(targets, list):
                staffing += sum(
                    1 for target in targets
                    if isinstance(target, dict)
                    and target.get("shift_id")
                    and str(target["shift_id"]) == shift_id
                )

    counts = [
        ("attendance", attendance),
        ("schedule", schedule),
        ("assignment", assignment),
        ("rotation", rotation),
        ("roster", roster),
        ("bko", bko),
        ("patrol", patrol),
        ("cleaning", cleaning),
        ("staffing", staffing),
    ]
    return [{"type": name, "count": count} for name, count in counts if count]


async def create(
    db: AsyncSession,
    ctx: TenantContext,
    payload: ShiftCreate,
    organization_id: UUID | None = None,
    request: Request | None = None,
) -> Shift:
    if isinstance(payload, UUID):
        payload, organization_id = organization_id, payload
    if isinstance(organization_id, Request):
        organization_id, request = None, organization_id
    org_id = _target_organization_id(ctx, organization_id)
    await tenant.require_active_organization(db, org_id)
    ctx.assert_org_access(org_id)
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    if payload.status != "active":
        raise ValidationError("A new shift template must start as active")

    # Legacy v1 callers can omit the site only when ownership is unambiguous.
    if payload.office_id is None:
        candidates = [site.id for site in await accessible_sites(db, ctx, org_id)
                      if site.status == "active" and _site_allowed(ctx, org_id, site.id, write=True)]
        if len(candidates) != 1:
            raise ValidationError("Pilih office_id dari lokasi aktif yang dapat dikelola.")
        payload = payload.model_copy(update={"office_id": candidates[0]})
    await require_site(db, ctx, org_id, payload.office_id, write=True)
    code = payload.code.upper()
    duplicate = await db.scalar(
        select(Shift.id).where(Shift.office_id == payload.office_id, Shift.code == code)
    )
    if duplicate:
        raise ConflictError("Shift code already exists in this office")
    _assert_crosses_midnight(payload.start_time, payload.end_time, payload.crosses_midnight)
    inherit_grace = (
        payload.inherit_grace if "inherit_grace" in payload.model_fields_set
        else "grace_period_minutes" not in payload.model_fields_set
    )
    _validate_timing(
        payload.start_time, payload.end_time, payload.break_duration_minutes,
        payload.grace_period_minutes, inherit_grace,
    )

    shift = Shift(
        office_id=payload.office_id,
        organization_id=org_id,
        name=payload.name,
        code=code,
        start_time=payload.start_time,
        end_time=payload.end_time,
        crosses_midnight=payload.crosses_midnight,
        break_duration_minutes=payload.break_duration_minutes,
        inherit_grace=inherit_grace,
        grace_period_minutes=payload.grace_period_minutes,
        status=payload.status,
    )
    db.add(shift)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Shift code already exists in this office") from exc
    await db.refresh(shift)
    await log_audit(
        db, ctx, action="shift.created", resource_type="shift",
        resource_id=shift.id, organization_id=org_id,
        after=snapshot(shift), request=request,
    )
    return shift


async def _load(db: AsyncSession, ctx: TenantContext, shift_id: UUID) -> Shift:
    shift = await repositories.get_shift(db, shift_id)
    if not shift:
        raise NotFoundError("Shift not found")
    ctx.assert_org_access(shift.organization_id)
    await require_site(db, ctx, shift.organization_id, shift.office_id, active=False)
    return shift


async def get(db: AsyncSession, ctx: TenantContext, shift_id: UUID) -> Shift:
    _assert_shift_read(ctx)
    shift = await _load(db, ctx, shift_id)
    shift.references = await reference_summary(db, shift)
    return shift


async def list_items(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: UUID | None = None,
    status: str | None = None,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    office_id: UUID | None = None,
) -> tuple[list[Shift], int]:
    _assert_shift_read(ctx)
    scoped_org_id = organization_id or ctx.organization_id
    ctx.assert_org_access(scoped_org_id)
    sites = await accessible_sites(db, ctx, scoped_org_id)
    ids = {site.id for site in sites}
    if office_id is not None:
        if office_id not in ids:
            raise ForbiddenError("Office outside scope")
        ids = {office_id}
    stmt = select(Shift).where(Shift.organization_id == scoped_org_id, Shift.office_id.in_(ids))
    statuses = _status_filter(status)
    if statuses is not None:
        stmt = stmt.where(Shift.status.in_(statuses))
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(func.lower(Shift.name).like(pattern), func.lower(Shift.code).like(pattern))
        )
    columns = {
        "created_at": Shift.created_at,
        "updated_at": Shift.updated_at,
        "name": Shift.name,
        "code": Shift.code,
        "status": Shift.status,
        "start_time": Shift.start_time,
    }
    column = columns.get(sort_by, Shift.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    items, total = await base.paginate(db, stmt, page, page_size)
    if items:
        today = local_today()
        count_stmt = (
            select(EmployeeShiftAssignment.shift_id, func.count(func.distinct(EmployeeShiftAssignment.employee_id)))
            .where(
                EmployeeShiftAssignment.shift_id.in_([item.id for item in items]),
                EmployeeShiftAssignment.effective_from <= today,
                EmployeeShiftAssignment.effective_until >= today,
            )
            .group_by(EmployeeShiftAssignment.shift_id)
        )
        counts = dict((await db.execute(count_stmt)).all())
        for item in items:
            item.assigned_employee_count = int(counts.get(item.id, 0))
    return items, total


async def update(
    db: AsyncSession,
    ctx: TenantContext,
    shift_id: UUID,
    payload: ShiftUpdate,
    request: Request | None = None,
) -> Shift:
    shift = await _load(db, ctx, shift_id)
    ctx.assert_org_manage(shift.organization_id)
    ctx.assert_read_only()
    await require_site(db, ctx, shift.organization_id, shift.office_id, active=False, write=True)
    await db.refresh(shift, with_for_update=True)

    data = payload.model_dump(exclude_unset=True)
    if "grace_period_minutes" in data:
        data.setdefault("inherit_grace", False)
    if "inherit_grace" in data and data["inherit_grace"] is None:
        raise ValidationError("inherit_grace must be true or false")
    for key in ("start_time", "end_time", "crosses_midnight", "break_duration_minutes",
                "grace_period_minutes", "status", "name", "code"):
        if key in data and data[key] is None:
            raise ValidationError(f"{key} cannot be null")
    data.pop("organization_id", None)
    if "code" in data:
        data["code"] = data["code"].upper()
    if {"start_time", "end_time", "crosses_midnight"} & data.keys():
        _assert_crosses_midnight(
            data.get("start_time", shift.start_time),
            data.get("end_time", shift.end_time),
            data.get("crosses_midnight", shift.crosses_midnight),
        )
    _validate_timing(
        data.get("start_time", shift.start_time),
        data.get("end_time", shift.end_time),
        data.get("break_duration_minutes", shift.break_duration_minutes),
        data.get("grace_period_minutes", shift.grace_period_minutes),
        data.get("inherit_grace", shift.inherit_grace),
    )
    if "status" in data and data["status"] != shift.status:
        allowed_transitions = {
            "active": {"inactive", "archived"},
            "inactive": {"active", "archived"},
            "archived": set(),
        }
        if data["status"] not in allowed_transitions.get(shift.status, set()):
            raise ConflictError("Archived shift templates cannot be reactivated")
    changed = {key for key, value in data.items() if getattr(shift, key, None) != value}
    if changed and not changed <= {"name", "status"}:
        references = await reference_summary(db, shift)
        if references:
            raise ConflictError(
                "Shift template is referenced by operational data; only name and status may change"
            )
    if "code" in data and data["code"] != shift.code:
        duplicate = await db.scalar(
            select(Shift.id).where(
                Shift.office_id == shift.office_id,
                Shift.code == data["code"],
                Shift.id != shift.id,
            )
        )
        if duplicate:
            raise ConflictError("Shift code already exists in this office")

    before = snapshot(shift)
    for key, value in data.items():
        setattr(shift, key, value)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Shift update conflicts with existing data") from exc
    await db.refresh(shift)
    await log_audit(
        db, ctx, action="shift.updated", resource_type="shift",
        resource_id=shift.id, organization_id=shift.organization_id,
        before=before, after=snapshot(shift), request=request,
    )
    return shift


async def create_rotation(
    db: AsyncSession,
    ctx: TenantContext,
    payload: ShiftRotationCreate,
    organization_id: UUID | None = None,
    request: Request | None = None,
) -> ShiftRotation:
    if isinstance(payload, UUID):
        payload, organization_id = organization_id, payload
    if isinstance(organization_id, Request):
        organization_id, request = None, organization_id
    org_id = _target_organization_id(ctx, organization_id)
    await tenant.require_active_organization(db, org_id)
    ctx.assert_org_access(org_id)
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    if payload.effective_until < payload.effective_from:
        raise ValidationError("effective_until must be on or after effective_from")

    code = payload.code.upper()
    duplicate = await db.scalar(
        select(ShiftRotation.id).where(
            ShiftRotation.organization_id == org_id, ShiftRotation.code == code
        )
    )
    if duplicate:
        raise ConflictError("Rotation code already exists in this organization")

    rotation = ShiftRotation(
        organization_id=org_id,
        name=payload.name,
        code=code,
        cycle_length_days=payload.cycle_length_days,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        status=payload.status,
    )
    db.add(rotation)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Rotation code already exists in this organization") from exc
    await db.refresh(rotation)
    rotation.items = []
    await log_audit(
        db, ctx, action="shift_rotation.created", resource_type="shift_rotation",
        resource_id=rotation.id, organization_id=org_id,
        after=snapshot(rotation), request=request,
    )
    return rotation


async def _load_rotation(
    db: AsyncSession, ctx: TenantContext, rotation_id: UUID
) -> ShiftRotation:
    rotation = await repositories.get_rotation(db, rotation_id)
    if not rotation:
        raise NotFoundError("Shift rotation not found")
    ctx.assert_org_access(rotation.organization_id)
    return rotation


async def attach_rotation_counts(
    db: AsyncSession, rotations: list[ShiftRotation]
) -> None:
    """Attach item/assignment counts per rotation (grouped queries, no N+1)."""
    ids = [rotation.id for rotation in rotations]
    if not ids:
        return
    item_rows = (await db.execute(
        select(ShiftRotationItem.rotation_id, func.count())
        .where(ShiftRotationItem.rotation_id.in_(ids))
        .group_by(ShiftRotationItem.rotation_id)
    )).all()
    assignment_rows = (await db.execute(
        select(ShiftRotationAssignment.rotation_id, func.count())
        .where(ShiftRotationAssignment.rotation_id.in_(ids))
        .group_by(ShiftRotationAssignment.rotation_id)
    )).all()
    item_counts = dict(item_rows)
    assignment_counts = dict(assignment_rows)
    for rotation in rotations:
        rotation.item_count = int(item_counts.get(rotation.id, 0))
        rotation.assignment_count = int(assignment_counts.get(rotation.id, 0))


async def attach_shift_names(
    db: AsyncSession, items: list[ShiftRotationItem]
) -> None:
    """Attach the shift name to each rotation item (single grouped query)."""
    shift_ids = {item.shift_id for item in items}
    if not shift_ids:
        return
    names = dict(
        (await db.execute(select(Shift.id, Shift.name).where(Shift.id.in_(shift_ids)))).all()
    )
    for item in items:
        item.shift_name = names.get(item.shift_id)


async def get_rotation(
    db: AsyncSession, ctx: TenantContext, rotation_id: UUID
) -> ShiftRotation:
    rotation = await _load_rotation(db, ctx, rotation_id)
    rotation.items = await repositories.list_rotation_items(db, rotation.id)
    await attach_shift_names(db, rotation.items)
    await attach_rotation_counts(db, [rotation])
    return rotation


async def list_rotations(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: UUID | None = None,
    status: str | None = None,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> tuple[list[ShiftRotation], int]:
    stmt = select(ShiftRotation)
    if not ctx.is_super_admin:
        stmt = stmt.where(ShiftRotation.organization_id.in_(ctx.organization_ids))
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(ShiftRotation.organization_id == organization_id)
    if status:
        stmt = stmt.where(ShiftRotation.status == status)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(ShiftRotation.name).like(pattern),
                func.lower(ShiftRotation.code).like(pattern),
            )
        )
    columns = {
        "created_at": ShiftRotation.created_at,
        "updated_at": ShiftRotation.updated_at,
        "name": ShiftRotation.name,
        "code": ShiftRotation.code,
        "status": ShiftRotation.status,
        "cycle_length_days": ShiftRotation.cycle_length_days,
        "effective_from": ShiftRotation.effective_from,
    }
    column = columns.get(sort_by, ShiftRotation.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    items, total = await base.paginate(db, stmt, page, page_size)
    await attach_rotation_counts(db, items)
    return items, total


async def update_rotation(
    db: AsyncSession,
    ctx: TenantContext,
    rotation_id: UUID,
    payload: ShiftRotationUpdate,
    request: Request | None = None,
) -> ShiftRotation:
    rotation = await _load_rotation(db, ctx, rotation_id)
    ctx.assert_org_manage(rotation.organization_id)
    ctx.assert_read_only()

    data = payload.model_dump(exclude_unset=True)
    data.pop("organization_id", None)
    data.pop("items", None)
    if data.get("code"):
        data["code"] = data["code"].upper()
    effective_from = data.get("effective_from", rotation.effective_from)
    effective_until = data.get("effective_until", rotation.effective_until)
    if effective_until < effective_from:
        raise ValidationError("effective_until must be on or after effective_from")
    if "cycle_length_days" in data:
        existing_items = await repositories.list_rotation_items(db, rotation.id)
        if data["cycle_length_days"] < len(existing_items):
            raise ConflictError("Cycle length cannot be smaller than the number of cycle items")
        if existing_items and data["cycle_length_days"] <= max(
            item.position for item in existing_items
        ):
            raise ConflictError("Cycle length cannot be smaller than an existing item position")
    if "code" in data and data["code"] != rotation.code:
        duplicate = await db.scalar(
            select(ShiftRotation.id).where(
                ShiftRotation.organization_id == rotation.organization_id,
                ShiftRotation.code == data["code"],
                ShiftRotation.id != rotation.id,
            )
        )
        if duplicate:
            raise ConflictError("Rotation code already exists in this organization")

    before = snapshot(rotation)
    for key, value in data.items():
        setattr(rotation, key, value)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Rotation update conflicts with existing data") from exc
    await db.refresh(rotation)
    rotation.items = await repositories.list_rotation_items(db, rotation.id)
    await attach_shift_names(db, rotation.items)
    await attach_rotation_counts(db, [rotation])
    await log_audit(
        db, ctx, action="shift_rotation.updated", resource_type="shift_rotation",
        resource_id=rotation.id, organization_id=rotation.organization_id,
        before=before, after=snapshot(rotation), request=request,
    )
    return rotation


async def add_rotation_item(
    db: AsyncSession,
    ctx: TenantContext,
    rotation_id: UUID,
    payload: ShiftRotationItemCreate,
    request: Request | None = None,
) -> ShiftRotationItem:
    rotation = await _load_rotation(db, ctx, rotation_id)
    ctx.assert_org_manage(rotation.organization_id)
    ctx.assert_read_only()

    shift = await repositories.get_shift(db, payload.shift_id)
    if not shift:
        raise NotFoundError("Shift not found")
    ctx.assert_org_access(shift.organization_id)
    if shift.organization_id != rotation.organization_id:
        raise ValidationError("Shift belongs to a different organization")
    await require_site(db, ctx, rotation.organization_id, shift.office_id, write=True)
    if shift.status != "active":
        raise ValidationError("Template shift tidak aktif")
    await db.refresh(rotation, with_for_update=True)
    existing = await db.scalars(select(Shift).join(
        ShiftRotationItem, ShiftRotationItem.shift_id == Shift.id
    ).where(ShiftRotationItem.rotation_id == rotation.id))
    if any(item.office_id != shift.office_id or item.status != "active" for item in existing):
        raise ValidationError("Rotasi harus memakai template aktif dari satu lokasi")
    if payload.position >= rotation.cycle_length_days:
        raise ValidationError("Position must be within the rotation cycle length")
    if await repositories.get_rotation_item_by_position(db, rotation.id, payload.position):
        raise ConflictError("Rotation position is already assigned")
    if await repositories.count_rotation_items(db, rotation.id) >= rotation.cycle_length_days:
        raise ConflictError("Rotation cycle already has the maximum number of items")

    item = ShiftRotationItem(
        organization_id=rotation.organization_id,
        rotation_id=rotation.id,
        shift_id=shift.id,
        position=payload.position,
    )
    db.add(item)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Rotation item conflicts with existing cycle data") from exc
    await db.refresh(item)
    await attach_shift_names(db, [item])
    rotation.items = await repositories.list_rotation_items(db, rotation.id)
    await log_audit(
        db, ctx, action="shift_rotation_item.created", resource_type="shift_rotation_item",
        resource_id=item.id, organization_id=rotation.organization_id,
        after=snapshot(item), request=request,
    )
    return item


create_shift = create
get_shift = get
list_shifts = list_items
update_shift = update


def _site_allowed(ctx, org_id, office_id, *, write=False):
    if ctx.is_super_admin:
        return True
    for grant in ctx.grants:
        if (grant.organization_id or ctx.user.organization_id) != org_id:
            continue
        if grant.name not in ({"hr_admin"} if write else SHIFT_TEMPLATE_READ_ROLES):
            continue
        if grant.office_id:
            if grant.office_id == office_id:
                return True
        elif grant.name in {"hr_admin", "auditor"} or office_id in ctx.employee_office_ids:
            return True
    return False


async def accessible_sites(db, ctx, org_id):
    _assert_shift_read(ctx)
    ctx.assert_org_access(org_id)
    sites = await db.scalars(select(Office).where(
        Office.organization_id == org_id, Office.deleted_at.is_(None)
    ).order_by(Office.name, Office.id))
    return [site for site in sites if _site_allowed(ctx, org_id, site.id)]


async def require_site(db, ctx, org_id, office_id, *, active=True, write=False):
    if not office_id or not _site_allowed(ctx, org_id, office_id, write=write):
        raise ForbiddenError("Office outside scope")
    site = await db.get(Office, office_id)
    if not site or site.organization_id != org_id or site.deleted_at:
        raise NotFoundError("Office not found")
    if active and site.status != "active":
        raise ValidationError("Lokasi tidak aktif")
    return site


async def copy_shifts(db, ctx, payload, request):
    from sqlalchemy.dialects.postgresql import insert

    ctx.assert_read_only()
    source = await db.get(Office, payload.source_office_id)
    if source is None:
        raise NotFoundError("Office not found")
    org = source.organization_id
    ctx.assert_org_manage(org)
    await tenant.require_active_organization(db, org)
    await require_site(db, ctx, org, source.id, write=True)
    destinations = sorted(set(payload.office_ids))
    if source.id in destinations:
        raise ValidationError("Lokasi tujuan harus berbeda")
    for site in destinations:
        await require_site(db, ctx, org, site, write=True)
    shifts = list(await db.scalars(select(Shift).where(
        Shift.id.in_(payload.shift_ids), Shift.office_id == source.id,
        Shift.organization_id == org, Shift.status == "active",
    ).order_by(Shift.code).with_for_update(read=True)))
    if len(shifts) != len(set(payload.shift_ids)):
        raise ValidationError("Pilih template aktif dari satu lokasi")
    conflicts = set((await db.execute(select(Shift.office_id, Shift.code).where(
        Shift.office_id.in_(destinations), Shift.code.in_([s.code for s in shifts])
    ))).all())
    fields = COPY_FIELDS
    rows = []
    for site in destinations:
        for shift in shifts:
            conflict = (site, shift.code) in conflicts
            created = None
            if not payload.preview and not conflict:
                created = await db.scalar(insert(Shift).values(
                    office_id=site, **{key: getattr(shift, key) for key in fields}
                ).on_conflict_do_nothing(index_elements=["office_id", "code"]).returning(Shift.id))
                conflict = created is None
            rows.append(dict(office_id=str(site), source_id=str(shift.id), code=shift.code,
                             created_id=str(created) if created else None,
                             reason="Kode sudah digunakan" if conflict else None))
    if not payload.preview:
        await log_audit(db, ctx, action="shift.copied", resource_type="shift",
                        organization_id=org, after={"source_office_id": str(source.id), "rows": rows},
                        request=request)
    return rows


COPY_FIELDS = ("organization_id", "name", "code", "start_time", "end_time", "crosses_midnight",
               "break_duration_minutes", "inherit_grace", "grace_period_minutes", "status")


def _unused_query(ctx, org):
    ctx.assert_org_manage(org)
    ctx.assert_read_only()
    if not ctx.is_super_admin and not any(
        g.name == "hr_admin" and (g.organization_id or ctx.organization_id) == org and not g.office_id
        for g in ctx.grants
    ):
        raise ForbiddenError("Organization-wide management required")
    return select(Shift, ShiftSiteReview).join(
        ShiftSiteReview, ShiftSiteReview.record_id == Shift.id
    ).where(ShiftSiteReview.kind == "unused", ShiftSiteReview.organization_id == org,
            Shift.organization_id == org, Shift.office_id.is_(None))


async def unused_templates(db, ctx, org):
    rows = await db.execute(_unused_query(ctx, org).order_by(Shift.code))
    return [dict(id=s.id, code=s.code, name=s.name, status=s.status,
                 start_time=s.start_time, end_time=s.end_time) for s, _ in rows]


async def resolve_unused(db, ctx, org, shift_id, office_id, request):
    await tenant.require_active_organization(db, org)
    await require_site(db, ctx, org, office_id, write=True)
    row = (await db.execute(_unused_query(ctx, org).where(Shift.id == shift_id).with_for_update())).first()
    if not row:
        raise NotFoundError("Template tidak lagi menunggu peninjauan")
    source, pending = row
    shift = Shift(office_id=office_id, **{key: getattr(source, key) for key in COPY_FIELDS})
    db.add(shift)
    await db.delete(pending)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Shift code already exists in this office") from exc
    await log_audit(db, ctx, action="shift.migration_resolved", resource_type="shift",
                    resource_id=shift.id, organization_id=org, before={"legacy_id":str(shift_id)},
                    after=snapshot(shift), request=request)
    return shift
