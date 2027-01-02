import hashlib
import json
from hmac import compare_digest
from secrets import token_urlsafe
from types import SimpleNamespace
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import cast, and_, case, delete, or_, select, text, func, literal_column
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.schedules.services.team_workflow import _timezone
from app.schedules.services.shift_matrix_service import _week_query, _window

from app.backups.receipts import fingerprint
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import DEFAULT_TIMEZONE
from app.models.entities import (
    AttendanceRecord,
    AuditLog,
    User,
    CommandNotification,
    ClientCompany,
    ClientServiceContract,
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    LeaveAbsence,
    RosterAssignment,
    RosterPost,
    GuardCheckpoint,
    Office,
    PatrolRoute,
    PatrolRouteAssignment,
    PatrolRouteCheckpoint,
    PatrolRouteSkip,
    PatrolScan,
    Position,
    SosEvent,
    Shift,
    ShiftScheduleWeek,
    VisitorLog,
    LeaveRequest,
)
from app.guard.schemas import GuardCheckpointResponse, PatrolRouteAssignmentCreate
from app.permissions.context import DIRECT_REPORT_REVIEW_ROLES, EMPLOYEE, SUPERVISOR, TenantContext
from app.repositories.base import paginate
from app.services.photo_formats import decode_operational_photo
from app.services.media_retention import operational_photo_is_expired
from app.services.media_object_keys import server_photo_key, site_date
from app.services.attendance_evidence_service import put_storage_bytes, signed_url_for
from app.services.audit_service import log_audit
from app.services.storage_profile_service import get_active_target, get_target_for_profile_id
from app.services.sync_media_service import verify_direct_upload

COMMAND_ROLES = {"super_admin", "hr_admin", "office_admin", "bujp_admin", "squad_leader", "korlap"}
READ_ALL_ROLES = {"super_admin", "hr_admin", "auditor"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def _get_office(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await db.get(Office, office_id)
    if office is None:
        raise NotFoundError("Office not found")
    ctx.assert_org_access(office.organization_id)
    if not ctx.can_access_office(office.organization_id, office.id):
        raise ForbiddenError("Office scope required")
    return office


async def _checkpoint_geofence(db: AsyncSession, *, checkpoint: GuardCheckpoint, latitude: float, longitude: float, gps_accuracy_meters: float) -> dict:
    row = (await db.execute(text("""
        SELECT ST_DWithin(ST_SetSRID(ST_MakePoint(:clon,:clat),4326)::geography, ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography, :radius) AS within_radius,
               ST_Distance(ST_SetSRID(ST_MakePoint(:clon,:clat),4326)::geography, ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography) AS distance_meters
    """), {
        "clon": checkpoint.longitude, "clat": checkpoint.latitude,
        "lon": longitude, "lat": latitude, "radius": checkpoint.geofence_radius_meters,
    })).mappings().first()
    distance = float(row["distance_meters"]) if row and row["distance_meters"] is not None else None
    within = bool(row["within_radius"]) if row and row["within_radius"] is not None else False
    status = "inside" if within else "outside"
    if gps_accuracy_meters > 100:
        status = "poor_accuracy"
    return {"status": status, "distance_meters": distance}


PROGRESS_SCAN_STATUSES = ("gps_verified", "qr_verified", "approved")


def _validate_checkpoint_policy(method, latitude, longitude, indoor_reference):
    if (latitude is None) != (longitude is None):
        raise ValidationError("Isi latitude dan longitude bersama-sama.")
    if method == "qr_gps" and latitude is None:
        raise ValidationError("Koordinat wajib untuk QR + GPS.")
    if method == "qr_primary" and not (indoor_reference or "").strip():
        raise ValidationError("Isi lantai atau penanda fisik untuk checkpoint indoor.")


FIELD_CHECKPOINT_ROLES = {"squad_leader", "korlap"}
CHECKPOINT_APPROVER_ROLES = {"super_admin", "hr_admin", "office_admin", "bujp_admin", "korlap"}


async def create_checkpoint(db: AsyncSession, ctx: TenantContext, payload, request=None, *, field_draft=False) -> GuardCheckpoint:
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Checkpoint management permission required")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    if field_draft and (office.deleted_at is not None or office.status != "active"):
        raise ValidationError("Pilih lokasi operasional aktif.")
    if not payload.name.strip() or not payload.code.strip():
        raise ValidationError("Nama dan kode checkpoint wajib diisi.")
    if payload.post_id:
        post = await db.get(RosterPost, payload.post_id)
        if not post or post.organization_id != office.organization_id or post.office_id != office.id:
            raise ValidationError("Pos harus berada di lokasi checkpoint.")
    _validate_checkpoint_policy(payload.verification_method, payload.latitude, payload.longitude, payload.indoor_reference)
    item = GuardCheckpoint(
        organization_id=office.organization_id,
        office_id=office.id,
        post_id=payload.post_id,
        name=payload.name.strip(),
        code=payload.code.strip(),
        qr_token_hash=_hash_token(token_urlsafe(32) if field_draft else payload.qr_token),
        nfc_token_hash=_hash_token(payload.nfc_token) if not field_draft and payload.nfc_token else None,
        status="inactive" if field_draft else "active",
        field_draft=field_draft,
        requires_scan_photo=False if field_draft else payload.requires_scan_photo,
        verification_method=payload.verification_method,
        indoor_reference=(payload.indoor_reference or "").strip() or None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        geofence_radius_meters=payload.geofence_radius_meters,
        created_by=ctx.user.id,
    )
    db.add(item)
    try:
        await db.flush()
    except IntegrityError as exc:
        if "uq_guard_checkpoints_office_code" in str(exc.orig):
            raise ConflictError("Checkpoint code already exists for office") from exc
        raise
    await log_audit(db, ctx, action="guard.checkpoint_drafted" if field_draft else "guard.checkpoint_created", resource_type="guard_checkpoint", resource_id=item.id, after={"office_id": str(item.office_id), "code": item.code}, request=request)
    return item


async def _managed_checkpoint(db, ctx, checkpoint_id, *, lock=False):
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Checkpoint management permission required")
    item = await db.get(GuardCheckpoint, checkpoint_id, with_for_update=lock)
    if not item or item.status == "archived":
        raise NotFoundError("Checkpoint not found")
    await _get_office(db, ctx, item.office_id)
    return item


async def checkpoint_registration_sites(db, ctx):
    if not ctx.roles & FIELD_CHECKPOINT_ROLES:
        raise ForbiddenError("Pendaftaran checkpoint lapangan tersedia untuk Danru dan Korlap.")
    ctx.assert_read_only()
    stmt = select(Office).where(
        Office.organization_id.in_(ctx.organization_ids), Office.id.in_(ctx.office_ids or ctx.employee_office_ids),
        Office.deleted_at.is_(None), Office.status == "active",
    ).order_by(Office.name)
    return [{"id": row.id, "name": row.name} for row in await db.scalars(stmt)]


async def create_checkpoint_draft(db, ctx, payload, request):
    if not ctx.roles & FIELD_CHECKPOINT_ROLES:
        raise ForbiddenError("Pendaftaran checkpoint lapangan tersedia untuk Danru dan Korlap.")
    photo, content_type = decode_operational_photo(payload.reference_photo_base64)
    item = await create_checkpoint(db, ctx, payload, request, field_draft=True)
    storage_key = f"guard/checkpoint-reference/{item.organization_id}/{item.id}/{uuid4()}"
    target = await get_active_target(db)
    backend = put_storage_bytes(target, storage_key=storage_key, data=photo, content_type=content_type)
    item.metadata_json = {"reference_photo": {
        "key": storage_key, "backend": backend, "content_type": content_type,
        "profile_id": str(target.profile_id) if target.profile_id else None,
    }}
    return item


def _can_approve_checkpoint(ctx, item):
    return bool((ctx.is_super_admin or ctx.roles & CHECKPOINT_APPROVER_ROLES) and item.created_by != ctx.user.id and not ctx.is_auditor)


async def approve_checkpoint_draft(db, ctx, checkpoint_id, payload, request):
    ctx.assert_read_only()
    item = await _managed_checkpoint(db, ctx, checkpoint_id, lock=True)
    if not _can_approve_checkpoint(ctx, item):
        raise ForbiddenError("Draf harus ditinjau oleh pengelola lain dalam cakupan lokasi.")
    if not item.field_draft:
        raise ConflictError("Checkpoint ini sudah ditinjau atau bukan draf lapangan.")
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise ValidationError("Isi alasan persetujuan.")
    _validate_checkpoint_policy(item.verification_method, item.latitude, item.longitude, item.indoor_reference)
    token = token_urlsafe(32)
    item.field_draft = False
    item.status = "active"
    item.qr_token_hash = _hash_token(token)
    await log_audit(db, ctx, action="guard.checkpoint_draft_approved", resource_type="guard_checkpoint",
                    resource_id=item.id, organization_id=item.organization_id, after={"reason": reason}, request=request)
    return item, token


async def checkpoint_history(db, ctx, checkpoint_id, *, page, page_size):
    item = await _managed_checkpoint(db, ctx, checkpoint_id)
    stmt = select(AuditLog).where(
        AuditLog.organization_id == item.organization_id,
        or_(and_(AuditLog.resource_type == "guard_checkpoint", AuditLog.resource_id == item.id,
                 AuditLog.action != "guard.checkpoint_reference_viewed"),
            and_(AuditLog.action == "guard.patrol_scan_reviewed", AuditLog.resource_type == "patrol_scan",
                 AuditLog.resource_id.in_(select(PatrolScan.id).where(
                     PatrolScan.organization_id == item.organization_id, PatrolScan.checkpoint_id == item.id,
                 )))),
    ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    rows, total = await paginate(db, stmt, page, page_size)
    users = {row.id: row.full_name for row in await db.scalars(select(User).where(User.id.in_(
        {row.actor_id for row in rows if row.actor_id},
    )))}
    return [{"id": row.id, "action": row.action, "actor": users.get(row.actor_id),
             "created_at": row.created_at, "before": row.before_data, "after": row.after_data}
            for row in rows], total


async def _checkpoint_routes(db, checkpoints):
    rows = await db.execute(select(
        PatrolRouteCheckpoint.checkpoint_id, PatrolRoute.id, PatrolRoute.name, PatrolRoute.status,
    ).join(PatrolRoute, PatrolRoute.id == PatrolRouteCheckpoint.route_id)
      .where(PatrolRouteCheckpoint.checkpoint_id.in_([item.id for item in checkpoints]))
      .order_by(PatrolRoute.name))
    by_checkpoint = {}
    for checkpoint_id, route_id, name, status in rows:
        by_checkpoint.setdefault(checkpoint_id, []).append(dict(id=route_id, name=name, status=status))
    return by_checkpoint


async def checkpoint_catalog(db, ctx, *, office_id, search, status, page, page_size):
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Checkpoint management permission required")
    stmt = select(GuardCheckpoint).where(GuardCheckpoint.status != "archived")
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(GuardCheckpoint.office_id == office.id, GuardCheckpoint.organization_id == office.organization_id)
    elif not ctx.is_super_admin:
        stmt = stmt.where(GuardCheckpoint.organization_id.in_(ctx.organization_ids))
        if not (ctx.roles & READ_ALL_ROLES):
            stmt = stmt.where(GuardCheckpoint.office_id.in_(ctx.office_ids or ctx.employee_office_ids))
    if status == "draft":
        stmt = stmt.where(GuardCheckpoint.field_draft.is_(True))
    elif status:
        stmt = stmt.where(GuardCheckpoint.status == status, GuardCheckpoint.field_draft.is_(False))
    if search:
        stmt = stmt.where(or_(GuardCheckpoint.name.icontains(search, autoescape=True),
                              GuardCheckpoint.code.icontains(search, autoescape=True)))
    points, total = await paginate(db, stmt.order_by(GuardCheckpoint.name, GuardCheckpoint.id), page, page_size)
    routes = await _checkpoint_routes(db, points)
    offices = {office.id: office.name for office in await db.scalars(
        select(Office).where(Office.id.in_({point.office_id for point in points})),
    )}
    return [dict(**GuardCheckpointResponse.model_validate(point, from_attributes=True).model_dump(),
                 office_name=offices.get(point.office_id), routes=routes.get(point.id, []),
                 has_reference_photo=bool((point.metadata_json or {}).get("reference_photo")),
                 can_approve=point.field_draft and _can_approve_checkpoint(ctx, point)) for point in points], total


async def _checkpoint_impact(db, item):
    routes = await _checkpoint_routes(db, [item])
    office = await db.get(Office, item.office_id)
    now = _now()
    local_date = now.astimezone(_timezone(office)).date()
    rows = await db.execute(select(
        PatrolRouteAssignment.id, PatrolRouteAssignment.duty_date, PatrolRouteAssignment.planned_start,
        PatrolRouteAssignment.planned_end, PatrolRoute.name.label("route_name"),
    ).join(PatrolRoute, PatrolRoute.id == PatrolRouteAssignment.route_id)
      .where(PatrolRouteAssignment.office_id == item.office_id,
             PatrolRouteAssignment.organization_id == item.organization_id,
             PatrolRouteAssignment.finalized_at.is_(None),
             or_(PatrolRouteAssignment.planned_end > now,
                 and_(PatrolRouteAssignment.planned_end.is_(None),
                      PatrolRouteAssignment.duty_date >= local_date)),
             cast(PatrolRouteAssignment.checkpoint_snapshot, JSONB).contains([{"id": str(item.id)}]))
      .order_by(PatrolRouteAssignment.duty_date, PatrolRouteAssignment.planned_start))
    return dict(routes=routes.get(item.id, []), assignments=[dict(row._mapping) for row in rows])


async def checkpoint_impact(db, ctx, checkpoint_id):
    return await _checkpoint_impact(db, await _managed_checkpoint(db, ctx, checkpoint_id))


async def update_checkpoint(db, ctx, checkpoint_id, payload, request=None):
    ctx.assert_read_only()
    item = await _managed_checkpoint(db, ctx, checkpoint_id, lock=True)
    values = {key: value for key, value in payload.model_dump(exclude_unset=True).items()
              if value is not None or key in {"latitude", "longitude", "indoor_reference"}}
    if "indoor_reference" in values:
        values["indoor_reference"] = (values["indoor_reference"] or "").strip() or None
    _validate_checkpoint_policy(*(values.get(key, getattr(item, key))
                                  for key in ("verification_method", "latitude", "longitude", "indoor_reference")))
    for field in ("name", "code"):
        if field in values:
            values[field] = values[field].strip()
            if not values[field]:
                raise ValidationError("Nama dan kode checkpoint wajib diisi.")
    reason = (values.pop("reason", None) or "").strip()
    token = values.pop("qr_token", None)
    if item.field_draft and (values.get("status") == "active" or token is not None):
        raise ConflictError("Setujui draf lapangan melalui tindakan Tinjau draf.")
    if token is not None:
        values["qr_token_hash"] = _hash_token(token)
    protected = {"latitude", "longitude", "geofence_radius_meters", "qr_token_hash", "status", "verification_method", "indoor_reference", "requires_scan_photo"}
    if any(key in protected and getattr(item, key) != value for key, value in values.items()):
        if (await _checkpoint_impact(db, item))["assignments"]:
            raise ConflictError("Checkpoint dipakai oleh putaran berjalan atau terjadwal.")
    changes = {key: value for key, value in values.items() if getattr(item, key) != value}
    audit_before = {key: getattr(item, key) for key in changes if key != "qr_token_hash"}
    for key, value in values.items():
        setattr(item, key, value)
    try:
        await db.flush()
    except IntegrityError as exc:
        if "uq_guard_checkpoints_office_code" in str(exc.orig):
            raise ConflictError("Kode checkpoint sudah digunakan di lokasi ini.") from exc
        raise
    await log_audit(db, ctx, action="guard.checkpoint_updated", resource_type="guard_checkpoint",
                    resource_id=item.id, organization_id=item.organization_id,
                    before=audit_before, after={
                        "changes": {key: value for key, value in changes.items() if key != "qr_token_hash"},
                        "qr_replaced": "qr_token_hash" in changes, "reason": reason or None,
                    }, request=request)
    return item


async def verify_checkpoint_label(db, ctx, checkpoint_id, token):
    item = await _managed_checkpoint(db, ctx, checkpoint_id)
    if not compare_digest(item.qr_token_hash, _hash_token(token)):
        raise ValidationError("Token QR tidak cocok dengan checkpoint.")
    return dict(name=item.name, code=item.code)


def _read_office_ids(ctx: TenantContext) -> list[UUID] | None:
    if ctx.roles & READ_ALL_ROLES:
        return None
    allowed = ctx.office_ids or ctx.employee_office_ids
    if not allowed:
        raise ForbiddenError("Office scope required")
    return list(allowed)


def _security_contracts():
    contract = ClientServiceContract
    return select(contract.id).join(ClientCompany, and_(
        ClientCompany.id == contract.client_company_id,
        ClientCompany.organization_id == contract.organization_id,
    )).where(contract.service_line == "security", contract.status == "active", ClientCompany.status == "active")


def _client_covers(client_id, model, day):
    contract = ClientServiceContract
    return _security_contracts().where(
        contract.client_company_id == client_id,
        contract.organization_id == model.organization_id,
        contract.office_id == model.office_id,
        contract.start_date <= day,
        or_(contract.end_date.is_(None), contract.end_date >= day),
    ).exists()


async def patrol_clients(db, ctx):
    """Include all periods so the same filter works for multi-day summaries."""
    contract = ClientServiceContract
    stmt = _security_contracts().join(Office, and_(
        Office.id == contract.office_id, Office.organization_id == contract.organization_id,
    )).with_only_columns(ClientCompany.id, ClientCompany.name, Office.id, Office.name)
    if not ctx.is_super_admin:
        stmt = stmt.where(contract.organization_id.in_(ctx.organization_ids))
        if not ctx.roles & READ_ALL_ROLES:
            stmt = stmt.where(contract.office_id.in_(ctx.office_ids or ctx.employee_office_ids))
    clients = {}
    for key, name, office, site in await db.execute(stmt.distinct().order_by(ClientCompany.name, Office.name)):
        item = clients.setdefault(key, dict(id=key, name=name, offices=[]))
        item["offices"].append(dict(id=office, name=site))
    return list(clients.values())


async def list_scans(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    office_id: UUID | None,
    date_from: date | None,
    date_to: date | None,
    finding_status: str | None,
    page: int,
    page_size: int,
    duty_basis: bool = False,
    shift_id: UUID | None = None,
    assignment_id: UUID | None = None,
    include_evidence: bool = True,
    client_id: UUID | None = None,
):
    known_timezone = select(literal_column("pg_timezone_names.name")).select_from(text("pg_timezone_names"))
    site_timezone = case((Office.timezone.in_(known_timezone), Office.timezone), else_=DEFAULT_TIMEZONE)
    local_day = func.date(func.timezone(site_timezone, PatrolScan.scanned_at))
    duty_day = func.coalesce(PatrolRouteAssignment.duty_date, local_day)
    stmt = (
        select(
            PatrolScan,
            GuardCheckpoint.code,
            GuardCheckpoint.name,
            Employee.full_name, Office.name.label("office_name"), site_timezone.label("site_timezone"),
            duty_day.label("work_date"), local_day.label("local_day"),
        )
        .join(GuardCheckpoint, GuardCheckpoint.id == PatrolScan.checkpoint_id)
        .join(Employee, Employee.id == PatrolScan.employee_id)
        .join(Office, Office.id == PatrolScan.office_id)
        .outerjoin(PatrolRouteAssignment, and_(
            PatrolRouteAssignment.id == PatrolScan.route_assignment_id,
            PatrolRouteAssignment.organization_id == PatrolScan.organization_id,
            PatrolRouteAssignment.office_id == PatrolScan.office_id,
        ))
    )
    if not ctx.is_super_admin:
        stmt = stmt.where(PatrolScan.organization_id.in_(ctx.organization_ids))
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(PatrolScan.office_id == office.id)
    else:
        allowed = _read_office_ids(ctx)
        if allowed is not None:
            stmt = stmt.where(PatrolScan.office_id.in_(allowed))
    if client_id:
        stmt = stmt.where(_client_covers(client_id, PatrolScan, duty_day))
    date_column = duty_day if duty_basis else func.date(PatrolScan.scanned_at)
    if date_from:
        stmt = stmt.where(date_column >= date_from)
    if date_to:
        stmt = stmt.where(date_column <= date_to)
    if shift_id:
        stmt = stmt.where(PatrolRouteAssignment.shift_id == shift_id)
    if assignment_id:
        stmt = stmt.where(PatrolRouteAssignment.id == assignment_id)
    if finding_status:
        stmt = stmt.where(PatrolScan.finding_status == finding_status)
    total = int(await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
    if finding_status == "incident":
        stmt = stmt.order_by(case(
            (PatrolScan.incident_status == "resolved", 3),
            (PatrolScan.incident_priority == "urgent", 0),
            (PatrolScan.incident_status.in_(["open", "in_progress"]), 1),
            else_=2,
        ))
    rows = (
        await db.execute(
            stmt.order_by(PatrolScan.scanned_at.desc(), PatrolScan.id.desc()).limit(page_size).offset((page - 1) * page_size)
        )
    ).all()
    expired_scan_ids = {scan.id for scan, *_ in rows if scan.photo_storage_key and (
        scan.photo_expired_at is not None or operational_photo_is_expired("patrol", scan.scanned_at)
    )}
    photo_targets: dict[UUID | None, object] = {}
    for scan, *_ in rows if include_evidence else ():
        profile_id = scan.photo_storage_profile_id
        if (scan.id not in expired_scan_ids and scan.photo_storage_backend == "s3"
                and scan.photo_storage_key and profile_id not in photo_targets):
            try:
                photo_targets[profile_id] = await get_target_for_profile_id(db, profile_id)
            except Exception:
                photo_targets[profile_id] = None
    return [
        {
            "id": scan.id,
            "_organization_id": scan.organization_id,
            "checkpoint_id": scan.checkpoint_id,
            "checkpoint_code": code,
            "checkpoint_name": name,
            "office_id": scan.office_id,
            "office_name": office_name,
            "timezone": site_timezone,
            "duty_date": work_date,
            "after_duty_date": local_date > work_date,
            "assignment_id": scan.route_assignment_id,
            "employee_id": scan.employee_id,
            "employee_name": employee_name,
            "scan_method": scan.scan_method,
            "finding_status": scan.finding_status,
            "incident_status": scan.incident_status,
            "incident_priority": scan.incident_priority,
            "geofence_status": scan.geofence_status,
            "verification_status": scan.verification_status,
            "distance_meters": scan.distance_meters,
            "note": scan.note,
            "photo_url": (
                signed_url_for(
                    photo_targets.get(scan.photo_storage_profile_id),
                    scan.photo_storage_backend,
                    scan.photo_storage_key,
                )
                if include_evidence and scan.photo_storage_key and scan.id not in expired_scan_ids else None
            ),
            "photo_expired": scan.id in expired_scan_ids,
            "has_photo": bool(include_evidence and scan.photo_storage_key and scan.id not in expired_scan_ids),
            "scanned_at": scan.scanned_at,
        }
        for scan, code, name, employee_name, office_name, site_timezone, work_date, local_date in rows
    ], total


async def update_incident_triage(db: AsyncSession, ctx: TenantContext, scan_id: UUID, payload, request=None):
    if not ctx.roles & COMMAND_ROLES:
        raise ForbiddenError("Incident triage permission required")
    ctx.assert_read_only()
    scan = await db.get(PatrolScan, scan_id)
    if scan is None or scan.finding_status != "incident":
        raise NotFoundError("Incident report not found")
    await _get_office(db, ctx, scan.office_id)
    scan = await db.scalar(select(PatrolScan).where(
        PatrolScan.id == scan_id, PatrolScan.organization_id == scan.organization_id,
    ).with_for_update().execution_options(populate_existing=True))
    if scan is None:
        raise NotFoundError("Incident report not found")
    before = {"status": scan.incident_status, "priority": scan.incident_priority}
    after = {"status": payload.status, "priority": payload.priority}
    if before != after:
        scan.incident_status = payload.status
        scan.incident_priority = payload.priority
        await db.flush()
        await log_audit(
            db, ctx, action="guard.incident_triaged", resource_type="patrol_scan",
            resource_id=scan.id, organization_id=scan.organization_id,
            before=before, after=after, request=request,
        )
    return payload


async def team_status(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, duty_date: date):
    stmt = (
        select(PatrolRouteAssignment, PatrolRoute.name, Employee.full_name)
        .join(PatrolRoute, PatrolRoute.id == PatrolRouteAssignment.route_id)
        .join(Employee, Employee.id == PatrolRouteAssignment.employee_id)
        .where(PatrolRouteAssignment.duty_date == duty_date)
    )
    if not ctx.is_super_admin:
        stmt = stmt.where(PatrolRouteAssignment.organization_id.in_(ctx.organization_ids))
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(PatrolRouteAssignment.office_id == office.id)
    else:
        allowed = _read_office_ids(ctx)
        if allowed is not None:
            stmt = stmt.where(PatrolRouteAssignment.office_id.in_(allowed))
    assignments = (await db.execute(stmt.order_by(Employee.full_name))).all()
    if not assignments:
        return []
    result = []
    for assignment, route_name, employee_name in assignments:
        progress = await _progress(db, assignment)
        points = progress["checkpoints"]
        scan_filter = PatrolScan.route_assignment_id == assignment.id
        if assignment.planned_start is None:
            start, end = await _assignment_window(db, assignment)
            scan_filter = or_(scan_filter, and_(
                PatrolScan.route_assignment_id.is_(None), PatrolScan.employee_id == assignment.employee_id,
                PatrolScan.office_id == assignment.office_id, PatrolScan.organization_id == assignment.organization_id,
                PatrolScan.scanned_at >= start, PatrolScan.scanned_at < end,
                PatrolScan.checkpoint_id.in_([UUID(point["id"]) for point in points]),
            ))
        scan_count, incident_count, last_scanned_at = (await db.execute(select(
            func.count(func.distinct(PatrolScan.checkpoint_id)).filter(PatrolScan.verification_status.in_(PROGRESS_SCAN_STATUSES)),
            func.count(PatrolScan.id).filter(PatrolScan.finding_status == "incident"),
            func.max(PatrolScan.scanned_at),
        ).where(scan_filter))).one()
        result.append({
            "employee_id": assignment.employee_id,
            "employee_name": employee_name,
            "route_name": route_name,
            "finalized": assignment.finalized_at is not None,
            "scan_count": scan_count,
            "incident_count": incident_count,
            "last_scanned_at": last_scanned_at,
            "checkpoint_count": len(points),
            "completed_checkpoint_count": sum(point["status"] == "scanned" for point in points),
            "skipped_checkpoint_count": sum(point["status"] == "skipped" for point in points),
        })
    return result


async def list_checkpoints(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, page: int, page_size: int):
    stmt = select(GuardCheckpoint).where(GuardCheckpoint.status != "archived")
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(
            GuardCheckpoint.organization_id == office.organization_id,
            GuardCheckpoint.office_id == office.id,
        )
    elif not ctx.is_super_admin:
        stmt = stmt.where(GuardCheckpoint.organization_id.in_(ctx.organization_ids))
        if not (ctx.roles & READ_ALL_ROLES):
            allowed = ctx.office_ids or ctx.employee_office_ids
            if not allowed:
                raise ForbiddenError("Office scope required")
            stmt = stmt.where(GuardCheckpoint.office_id.in_(allowed))
    stmt = stmt.order_by(GuardCheckpoint.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def _get_route(db: AsyncSession, ctx: TenantContext, route_id: UUID, *, manage: bool = False) -> PatrolRoute:
    route = await db.get(PatrolRoute, route_id)
    if route is None or route.status == "archived":
        raise NotFoundError("Patrol route not found")
    ctx.assert_org_access(route.organization_id)
    if not ctx.can_access_office(route.organization_id, route.office_id):
        raise ForbiddenError("Office scope required")
    if manage and not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Patrol route management permission required")
    return route


async def create_route(db: AsyncSession, ctx: TenantContext, payload, request=None) -> PatrolRoute:
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Patrol route management permission required")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    code = payload.code.strip().upper()
    existing = await db.scalar(
        select(PatrolRoute.id).where(
            PatrolRoute.office_id == payload.office_id,
            PatrolRoute.code == code,
            PatrolRoute.status != "archived",
        )
    )
    if existing is not None:
        raise ConflictError("Patrol route code already exists for office")
    route = PatrolRoute(
        organization_id=office.organization_id,
        office_id=office.id,
        code=code,
        status=payload.status,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        created_by=ctx.user.id,
    )
    db.add(route)
    try:
        await db.flush()
    except Exception as exc:
        await db.rollback()
        raise ConflictError("Patrol route code already exists for office") from exc
    await log_audit(db, ctx, action="guard.route_created", resource_type="patrol_route", resource_id=route.id, after={"office_id": str(route.office_id), "code": route.code}, request=request)
    return route


async def list_routes(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, include_archived: bool = False):
    stmt = (
        select(PatrolRoute, case(
            (func.count(PatrolRouteCheckpoint.checkpoint_id) == func.count(GuardCheckpoint.id), func.count(GuardCheckpoint.id)),
            else_=0,
        ))
        .outerjoin(PatrolRouteCheckpoint, PatrolRouteCheckpoint.route_id == PatrolRoute.id)
        .outerjoin(GuardCheckpoint, and_(GuardCheckpoint.id == PatrolRouteCheckpoint.checkpoint_id,
                                         GuardCheckpoint.status == "active"))
        .group_by(PatrolRoute.id)
    )
    if not include_archived:
        stmt = stmt.where(PatrolRoute.status != "archived")
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(
            PatrolRoute.organization_id == office.organization_id,
            PatrolRoute.office_id == office.id,
        )
    elif not ctx.is_super_admin:
        stmt = stmt.where(PatrolRoute.organization_id.in_(ctx.organization_ids))
        if not (ctx.roles & READ_ALL_ROLES):
            allowed = ctx.office_ids or ctx.employee_office_ids
            if not allowed:
                return []
            stmt = stmt.where(PatrolRoute.office_id.in_(allowed))
    return [(route, count) for route, count in (await db.execute(stmt.order_by(PatrolRoute.created_at.desc()))).all()]


async def update_route(db: AsyncSession, ctx: TenantContext, route_id: UUID, payload, request=None) -> PatrolRoute:
    route = await _get_route(db, ctx, route_id, manage=True)
    ctx.assert_read_only()
    await db.refresh(route, with_for_update=True)
    if payload.name is not None:
        route.name = payload.name.strip()
    if payload.description is not None:
        route.description = payload.description.strip() or None
    if payload.status is not None:
        if payload.status == "active" and not await _route_snapshot(db, route):
            raise ValidationError("Rute harus memiliki checkpoint aktif sebelum diaktifkan.")
        route.status = payload.status
    await log_audit(db, ctx, action="guard.route_updated", resource_type="patrol_route", resource_id=route.id, after={"status": route.status, "name": route.name}, request=request)
    return route


async def archive_route(db: AsyncSession, ctx: TenantContext, route_id: UUID, request=None) -> PatrolRoute:
    route = await _get_route(db, ctx, route_id, manage=True)
    ctx.assert_read_only()
    route.status = "archived"
    await log_audit(db, ctx, action="guard.route_archived", resource_type="patrol_route", resource_id=route.id, request=request)
    return route


async def list_route_checkpoints(db: AsyncSession, ctx: TenantContext, route_id: UUID) -> list[PatrolRouteCheckpoint]:
    route = await _get_route(db, ctx, route_id)
    rows = (await db.scalars(
        select(PatrolRouteCheckpoint)
        .where(PatrolRouteCheckpoint.route_id == route.id)
        .order_by(PatrolRouteCheckpoint.position)
    )).all()
    return list(rows)


async def set_route_checkpoints(db: AsyncSession, ctx: TenantContext, route_id: UUID, items, request=None) -> list[PatrolRouteCheckpoint]:
    route = await _get_route(db, ctx, route_id, manage=True)
    ctx.assert_read_only()
    await db.scalar(select(PatrolRoute.id).where(PatrolRoute.id == route.id).with_for_update())
    ids = [item.checkpoint_id for item in items]
    if ids:
        found = (await db.scalars(
            select(GuardCheckpoint.id).where(
                GuardCheckpoint.id.in_(ids),
                GuardCheckpoint.organization_id == route.organization_id,
                GuardCheckpoint.office_id == route.office_id,
                GuardCheckpoint.status == "active",
            )
        )).all()
        if len(set(found)) != len(set(ids)):
            raise ValidationError("Every checkpoint must be active at the route office")
    await db.execute(delete(PatrolRouteCheckpoint).where(PatrolRouteCheckpoint.route_id == route.id))
    rows = [
        PatrolRouteCheckpoint(
            organization_id=route.organization_id,
            office_id=route.office_id,
            route_id=route.id,
            checkpoint_id=item.checkpoint_id,
            position=item.position,
        )
        for item in items
    ]
    db.add_all(rows)
    await db.flush()
    await log_audit(db, ctx, action="guard.route_checkpoints_reordered", resource_type="patrol_route", resource_id=route.id, after={"count": len(rows)}, request=request)
    return rows


SECURITY_POSITION_PATTERN = "%security%"


def _week_start_for(duty_date: date) -> date:
    return duty_date - timedelta(days=duty_date.weekday())


def _security_shift_query(organization_id: UUID, office_id: UUID, duty_date: date, employee_id: UUID | None = None):
    stmt = (
        select(
            Employee.id.label("employee_id"),
            Employee.employee_number,
            Employee.full_name,
            Position.name.label("position_name"),
            Shift.id.label("shift_id"),
            Shift.name.label("shift_name"),
            Shift.start_time,
            Shift.end_time,
            Shift.crosses_midnight,
        )
        .join(EmployeeDailyShift, and_(
            EmployeeDailyShift.employee_id == Employee.id,
            EmployeeDailyShift.organization_id == organization_id,
            EmployeeDailyShift.work_date == duty_date,
        ))
        .join(Shift, and_(
            EmployeeDailyShift.includes_shift(Shift.id),
            Shift.organization_id == organization_id,
            Shift.office_id == office_id,
            Shift.status == "active",
        ))
        .join(Position, and_(
            Position.id == Employee.position_id,
            Position.organization_id == organization_id,
            Position.deleted_at.is_(None),
        ))
        .where(
            Employee.organization_id == organization_id,
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Position.name.ilike(SECURITY_POSITION_PATTERN),
            Employee.id.in_(
                select(EmployeeOffice.employee_id).where(
                    EmployeeOffice.organization_id == organization_id,
                    EmployeeOffice.office_id == office_id,
                )
            ),
        )
        .order_by(Shift.start_time.asc(), Employee.full_name.asc())
    )
    if employee_id is not None:
        stmt = stmt.where(Employee.id == employee_id)
    return stmt


async def _is_week_published(db: AsyncSession, organization_id: UUID, office_id: UUID, duty_date: date) -> bool:
    status = await db.scalar(
        select(ShiftScheduleWeek.status).where(
            ShiftScheduleWeek.organization_id == organization_id,
            ShiftScheduleWeek.office_id == office_id,
            ShiftScheduleWeek.week_start == _week_start_for(duty_date),
        )
    )
    return status == "published"


async def list_security_schedule(db: AsyncSession, ctx: TenantContext, *, office_id: UUID, duty_date: date) -> list:
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Patrol route management permission required")
    office = await _get_office(db, ctx, office_id)
    if not await _is_week_published(db, office.organization_id, office.id, duty_date):
        return []
    result = await db.execute(_security_shift_query(office.organization_id, office.id, duty_date))
    return list(result.all())


async def team_attendance(db: AsyncSession, ctx: TenantContext, *, duty_date: date) -> list[dict]:
    if not (ctx.roles & (COMMAND_ROLES | {SUPERVISOR})):
        raise ForbiddenError("Team attendance permission required")
    offices = (
        select(Office)
        .join(ShiftScheduleWeek, and_(
            ShiftScheduleWeek.office_id == Office.id,
            ShiftScheduleWeek.organization_id == Office.organization_id,
        ))
        .where(ShiftScheduleWeek.week_start == _week_start_for(duty_date),
               ShiftScheduleWeek.status == "published", Office.deleted_at.is_(None))
    )
    if not ctx.is_super_admin:
        offices = offices.where(Office.organization_id.in_(ctx.organization_ids))
    allowed = _read_office_ids(ctx)
    if allowed is not None:
        offices = offices.where(Office.id.in_(allowed))
    result = []
    for office in (await db.scalars(offices.order_by(Office.name))).unique().all():
        roster = (await db.execute(
            _security_shift_query(office.organization_id, office.id, duty_date)
        )).all()
        if not roster:
            continue
        records = (await db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.organization_id == office.organization_id,
                AttendanceRecord.office_id == office.id,
                AttendanceRecord.employee_id.in_([row.employee_id for row in roster]),
                AttendanceRecord.attendance_date == duty_date,
                AttendanceRecord.actual_check_in.is_not(None),
                AttendanceRecord.attendance_status != "rejected",
            ).order_by(AttendanceRecord.actual_check_in.asc(), AttendanceRecord.id)
        )).all()
        by_employee = {row.employee_id: row for row in records}
        for row in roster:
            record = by_employee.get(row.employee_id)
            status = "not_checked_in"
            if record is not None:
                if record.attendance_status == "pending_review" or record.approval_status == "pending":
                    status = "pending_review"
                elif record.actual_check_out is not None:
                    status = "checked_out"
                else:
                    status = "checked_in"
            result.append({
                "employee_id": row.employee_id, "employee_name": row.full_name,
                "office_id": office.id, "office_name": office.name,
                "shift_name": row.shift_name, "start_time": row.start_time, "end_time": row.end_time,
                "status": status, "check_in": record.actual_check_in if record else None,
                "check_out": record.actual_check_out if record else None,
            })
    return result


async def visitor_can_record(db: AsyncSession, ctx: TenantContext) -> bool:
    if ctx.is_auditor or ctx.is_client_viewer:
        return False
    if ctx.roles & COMMAND_ROLES:
        return True
    if EMPLOYEE not in ctx.roles or ctx.employee_id is None:
        return False
    return (await db.scalar(
        select(Employee.id).join(Position, and_(
            Position.id == Employee.position_id,
            Position.organization_id == Employee.organization_id,
        )).where(
            Employee.id == ctx.employee_id,
            Employee.organization_id == ctx.organization_id,
            Employee.service_line == "security", Employee.status == "active",
            Employee.deleted_at.is_(None), Position.deleted_at.is_(None),
            Position.name.ilike(SECURITY_POSITION_PATTERN),
        )
    )) is not None


async def _require_visitor_access(db: AsyncSession, ctx: TenantContext) -> None:
    if ctx.is_client_viewer or not (
        ctx.roles & (COMMAND_ROLES | READ_ALL_ROLES | {SUPERVISOR})
        or await visitor_can_record(db, ctx)
    ):
        raise ForbiddenError("Visitor log access permission required")


async def visitor_sites(db: AsyncSession, ctx: TenantContext) -> list[dict]:
    await _require_visitor_access(db, ctx)
    stmt = select(Office).where(Office.status == "active", Office.deleted_at.is_(None))
    if not ctx.is_super_admin:
        stmt = stmt.where(Office.organization_id.in_(ctx.organization_ids))
    allowed = _read_office_ids(ctx)
    if allowed is not None:
        stmt = stmt.where(Office.id.in_(allowed))
    can_record = await visitor_can_record(db, ctx)
    return [
        {"id": office.id, "name": office.name, "can_record": can_record}
        for office in (await db.scalars(stmt.order_by(Office.name, Office.id))).all()
        if ctx.can_access_office(office.organization_id, office.id)
    ]


def _visitor_visible():
    """No implicit TTL. Apply office policy only once approved and provisioned."""
    from app.models.security_journal import SecurityEntry as Entry

    days = (
        select(Entry.details["retain_days"].as_integer())
        .where(
            Entry.organization_id == VisitorLog.organization_id,
            Entry.office_id == VisitorLog.office_id,
            Entry.subject == VisitorLog.office_id,
            Entry.kind == "visitor_retention",
        )
        .order_by(Entry.version.desc()).limit(1).correlate(VisitorLog).scalar_subquery()
    )
    return or_(
        VisitorLog.checked_out_at.is_(None), days.is_(None),
        func.extract("epoch", func.now() - VisitorLog.checked_out_at) < days * 86400,
    )


async def create_visitor_log(db: AsyncSession, ctx: TenantContext, payload, request=None) -> VisitorLog:
    if not await visitor_can_record(db, ctx):
        raise ForbiddenError("Visitor log management permission required")
    office = await _get_office(db, ctx, payload.office_id)
    if office.status != "active" or office.deleted_at is not None:
        raise ConflictError("Visitor site is inactive")
    host_name = payload.host_name or None
    if payload.host_employee_id:
        host = await db.get(Employee, payload.host_employee_id)
        if (
            host is None
            or host.organization_id != office.organization_id
            or host.deleted_at is not None
            or host.status != "active"
        ):
            raise ValidationError("Host employee must be active in this organization")
        host_name = host.full_name
    values = dict(
        organization_id=office.organization_id,
        office_id=office.id,
        visitor_name=payload.visitor_name.strip(),
        badge=payload.badge.upper() if payload.badge else None,
        vehicle=payload.vehicle.upper() if payload.vehicle else None,
        admission=payload.admission,
        phone=payload.phone.strip() if payload.phone else None,
        company=payload.company.strip() if payload.company else None,
        purpose=payload.purpose.strip(),
        host_employee_id=payload.host_employee_id,
        host_name=host_name,
        note=payload.note.strip() if payload.note else None,
        created_by=ctx.user.id,
        request_id=payload.request_id,
    )
    if payload.badge:
        await db.scalar(select(Office.id).where(Office.id == office.id).with_for_update())
        assigned = await db.scalar(select(VisitorLog).where(
            VisitorLog.office_id == office.id, VisitorLog.badge == values["badge"],
            VisitorLog.checked_out_at.is_(None)))
        if assigned and (not payload.request_id or assigned.request_id != payload.request_id
                         or assigned.created_by != ctx.user.id):
            raise ConflictError("Kartu kunjungan masih digunakan.")
    if payload.request_id is None:
        item = VisitorLog(**values)
        db.add(item)
        await db.flush()
    else:
        item = await db.scalar(
            insert(VisitorLog).values(**values)
            .on_conflict_do_nothing(constraint="uq_visitor_created_by_request")
            .returning(VisitorLog)
        )
        if item is None:
            existing = await db.scalar(select(VisitorLog).where(
                _visitor_visible(), VisitorLog.created_by == ctx.user.id,
                VisitorLog.request_id == payload.request_id,
            ))
            if existing is None or any(getattr(existing, key) != value for key, value in values.items()):
                raise ConflictError("Visitor request ID already used for different details")
            return existing
    await log_audit(
        db, ctx, action="guard.visitor_checked_in", resource_type="visitor_log",
        resource_id=item.id, organization_id=office.organization_id,
        after={"office_id": str(office.id)},
        request=request,
    )
    return item


async def list_visitor_logs(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None) -> list[VisitorLog]:
    await _require_visitor_access(db, ctx)
    stmt = select(VisitorLog).where(_visitor_visible())
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(
            VisitorLog.organization_id == office.organization_id,
            VisitorLog.office_id == office.id,
        )
    elif not ctx.is_super_admin:
        stmt = stmt.where(VisitorLog.organization_id.in_(ctx.organization_ids))
        if not (ctx.roles & READ_ALL_ROLES):
            allowed = ctx.office_ids or ctx.employee_office_ids
            if allowed:
                stmt = stmt.where(VisitorLog.office_id.in_(allowed))
            else:
                return []
    return list((await db.scalars(stmt.order_by(VisitorLog.checked_in_at.desc()).limit(200))).all())


async def list_visitor_page(
    db: AsyncSession, ctx: TenantContext, *, office_id: UUID, active: bool,
    search: str | None, on_date: date | None, page: int, page_size: int,
):
    await _require_visitor_access(db, ctx)
    office = await _get_office(db, ctx, office_id)
    stmt = select(VisitorLog).where(
        VisitorLog.office_id == office.id, VisitorLog.organization_id == office.organization_id,
    )
    timestamp = VisitorLog.checked_in_at if active else VisitorLog.checked_out_at
    if active:
        stmt = stmt.where(VisitorLog.checked_out_at.is_(None))
    else:
        stmt = stmt.where(_visitor_visible(), VisitorLog.checked_out_at.is_not(None))
        if on_date is not None:
            tz = ZoneInfo(office.timezone or "UTC")
            start = datetime.combine(on_date, time.min, tzinfo=tz)
            end = datetime.combine(on_date + timedelta(days=1), time.min, tzinfo=tz)
            stmt = stmt.where(timestamp >= start, timestamp < end)
    if search and search.strip():
        stmt = stmt.where(or_(
            VisitorLog.visitor_name.icontains(search.strip(), autoescape=True),
            VisitorLog.company.icontains(search.strip(), autoescape=True),
            VisitorLog.host_name.icontains(search.strip(), autoescape=True),
        ))
    return await paginate(db, stmt.order_by(timestamp.desc(), VisitorLog.id.desc()), page, page_size)


async def checkout_visitor(db: AsyncSession, ctx: TenantContext, visitor_id: UUID, request=None) -> VisitorLog:
    if not await visitor_can_record(db, ctx):
        raise ForbiddenError("Visitor log management permission required")
    item = await db.get(VisitorLog, visitor_id)
    if item is None:
        raise NotFoundError("Visitor log not found")
    ctx.assert_org_access(item.organization_id)
    if not ctx.can_access_office(item.organization_id, item.office_id):
        raise ForbiddenError("Office scope required")
    item = await db.scalar(
        select(VisitorLog).where(VisitorLog.id == visitor_id, _visitor_visible())
        .with_for_update().execution_options(populate_existing=True)
    )
    if item is None:
        raise NotFoundError("Visitor log not found")
    if item.checked_out_at is not None:
        return item
    item.checked_out_at = _now()
    await db.flush()
    await log_audit(
        db, ctx, action="guard.visitor_checked_out", resource_type="visitor_log",
        resource_id=item.id, organization_id=item.organization_id,
        request=request,
    )
    return item


async def _route_snapshot(db, route):
    rows = (await db.execute(
        select(PatrolRouteCheckpoint.position, GuardCheckpoint)
        .join(GuardCheckpoint, GuardCheckpoint.id == PatrolRouteCheckpoint.checkpoint_id)
        .where(PatrolRouteCheckpoint.route_id == route.id, GuardCheckpoint.office_id == route.office_id,
               GuardCheckpoint.organization_id == route.organization_id)
        .order_by(GuardCheckpoint.id)
        .with_for_update(of=GuardCheckpoint)
    )).all()
    if any(item.status != "active" for _, item in rows):
        return []
    # Freeze evidence requirements, never credentials. Revoking a QR still takes effect.
    fields = ("verification_method", "requires_scan_photo", "indoor_reference",
              "latitude", "longitude", "geofence_radius_meters")
    return [{"id": str(item.id), "name": item.name, "code": item.code, "position": position,
             "rules": {key: getattr(item, key) for key in fields}}
            for position, item in sorted(rows, key=lambda pair: pair[0])]


async def _assignment_window(db, item):
    if item.planned_start is not None and item.planned_end is not None:
        return item.planned_start, item.planned_end
    # A legacy assignment without a recoverable shift uses its office's duty day.
    office = await db.get(Office, item.office_id)
    tz = _timezone(office)
    return (datetime.combine(item.duty_date, time.min, tz),
            datetime.combine(item.duty_date + timedelta(days=1), time.min, tz))


async def _legacy_scan_ids(db, assignment):
    start, end = await _assignment_window(db, assignment)
    return set((await db.scalars(select(PatrolScan.checkpoint_id).where(
        PatrolScan.route_assignment_id.is_(None),
        PatrolScan.verification_status.in_(PROGRESS_SCAN_STATUSES),
        PatrolScan.organization_id == assignment.organization_id, PatrolScan.office_id == assignment.office_id,
        PatrolScan.employee_id == assignment.employee_id,
        PatrolScan.scanned_at >= start, PatrolScan.scanned_at < end,
    ).distinct())).all())


async def _progress(db, assignment):
    linked = set((await db.scalars(select(PatrolScan.checkpoint_id).where(
        PatrolScan.route_assignment_id == assignment.id,
        PatrolScan.verification_status.in_(PROGRESS_SCAN_STATUSES),
    ).distinct())).all())
    if assignment.planned_start is None:
        linked |= await _legacy_scan_ids(db, assignment)
    skips = {row.checkpoint_id: row for row in await db.scalars(select(PatrolRouteSkip).where(
        PatrolRouteSkip.route_assignment_id == assignment.id,
    ))}
    points = []
    for point in assignment.checkpoint_snapshot:
        key = UUID(point["id"])
        skip = skips.get(key)
        status = "scanned" if key in linked else "skipped" if skip else "missing"
        points.append({**point, "status": status,
                       "reason": skip.reason if skip and status == "skipped" else None,
                       "note": skip.note if skip and status == "skipped" else None})
    preview = [str(assignment.id), str(assignment.employee_id), assignment.reassignment_history, points]
    token = hashlib.sha256(json.dumps(preview, sort_keys=True).encode()).hexdigest()
    return dict(assignment_id=assignment.id, checkpoints=points, preview_token=token,
                finalized_at=assignment.finalized_at, finalized_by=assignment.finalized_by)


async def route_assignment_progress(db, ctx, assignment_id):
    item = await _get_route_assignment(db, ctx, assignment_id, manage=True)
    return await _progress(db, item)


async def _published_shift_options(db, office, duty_date, *, lock=False):
    query = _week_query(office, _week_start_for(duty_date))
    week = await db.scalar(query.with_for_update() if lock else query)
    if week is None or week.status != "published":
        raise ValidationError("Jadwal shift untuk tanggal ini belum terbit.")
    result = await db.execute(_security_shift_query(office.organization_id, office.id, duty_date))
    return list(result.all())


async def _validate_patrol_worker(db, office, employee_id, duty_date, start, end, *, exclude=None, lock=True):
    from app.site_clients.lifecycle import duty_allowed
    await duty_allowed(db, office, "security", duty_date)
    if lock:
        await db.scalar(select(Employee.id).where(
            Employee.id == employee_id, Employee.organization_id == office.organization_id
        ).with_for_update())
    on_leave = await db.scalar(select(LeaveAbsence.id).where(
        LeaveAbsence.employee_id == employee_id, LeaveAbsence.organization_id == office.organization_id,
        LeaveAbsence.status == "approved", LeaveAbsence.start_date <= duty_date, LeaveAbsence.end_date >= duty_date,
    ).limit(1))
    if on_leave:
        raise ConflictError("Petugas sedang cuti.")
    rounds = await db.scalars(select(PatrolRouteAssignment).where(
        PatrolRouteAssignment.employee_id == employee_id,
        PatrolRouteAssignment.organization_id == office.organization_id,
        PatrolRouteAssignment.id != exclude if exclude else True,
        or_(
            and_(PatrolRouteAssignment.planned_start < end, PatrolRouteAssignment.planned_end > start),
            and_(PatrolRouteAssignment.planned_start.is_(None), PatrolRouteAssignment.duty_date.between(
                duty_date - timedelta(days=1), duty_date + timedelta(days=1),
            )),
        ),
    ))
    for item in rounds:
        prior_start, prior_end = await _assignment_window(db, item)
        if prior_start < end and prior_end > start:
            raise ConflictError("Jam bertumpuk dengan putaran patroli petugas.")
    if await _patrol_post_conflict(db, office, employee_id, start, end):
        raise ConflictError("Jam bertumpuk dengan tugas Jaga Pos petugas.")


async def _patrol_post_conflict(db, office, employee_id, start, end):
    return await db.scalar(select(RosterAssignment.id).where(
        RosterAssignment.organization_id == office.organization_id, RosterAssignment.employee_id == employee_id,
        RosterAssignment.source == "patrol_post", RosterAssignment.status.not_in(("replaced", "cancelled", "missed")),
        RosterAssignment.planned_start < end, RosterAssignment.planned_end > start,
    ).limit(1))


def _round_window(day, shift, office, planned_start, planned_end):
    shift_start, shift_end = _window(day, shift, _timezone(office))
    if (planned_start is None) != (planned_end is None):
        raise ValidationError("Isi kedua jam tugas atau gunakan jam shift.")
    start, end = planned_start or shift_start, planned_end or shift_end
    if (start.utcoffset() is None or end.utcoffset() is None or end <= start
        or start < shift_start or end > shift_end):
        raise ValidationError("Rentang waktu harus berada di dalam jam shift terbit.")
    return start, end


async def create_route_assignment(db: AsyncSession, ctx: TenantContext, payload, request=None) -> PatrolRouteAssignment:
    ctx.assert_read_only()
    route = await _get_route(db, ctx, payload.route_id, manage=True)
    await db.refresh(route, with_for_update=True)
    if route.status != "active":
        raise ValidationError("Rute sudah tidak aktif.")
    office = await db.get(Office, route.office_id)
    options = await _published_shift_options(db, office, payload.duty_date, lock=True)
    eligible = next((entry for entry in options
                     if (not payload.employee_id or entry.employee_id == payload.employee_id)
                     and (not payload.shift_id or entry.shift_id == payload.shift_id)), None)
    if eligible is None:
        raise ValidationError("Pilih shift Security terbit dan petugas dari lokasi yang sama.")
    snapshot = await _route_snapshot(db, route)
    if not snapshot:
        raise ValidationError("Rute belum siap. Tambahkan checkpoint aktif sebelum menugaskan.")
    shift = await db.get(Shift, eligible.shift_id)
    start, end = _round_window(payload.duty_date, shift, office, payload.planned_start, payload.planned_end)
    if payload.employee_id:
        await _validate_patrol_worker(db, office, payload.employee_id, payload.duty_date, start, end)
    else:
        duplicate = await db.scalar(select(PatrolRouteAssignment.id).where(
            PatrolRouteAssignment.route_id == route.id, PatrolRouteAssignment.employee_id.is_(None),
            PatrolRouteAssignment.shift_id == shift.id, PatrolRouteAssignment.planned_start == start,
            PatrolRouteAssignment.planned_end == end,
        ).limit(1))
        if duplicate:
            raise ConflictError("Putaran tanpa petugas dengan jam tersebut sudah ada.")
    item = PatrolRouteAssignment(
        organization_id=route.organization_id, office_id=route.office_id, route_id=route.id,
        employee_id=payload.employee_id, duty_date=payload.duty_date, shift_id=shift.id,
        planned_start=start, planned_end=end, checkpoint_snapshot=snapshot, created_by=ctx.user.id,
    )
    db.add(item)
    await db.flush()
    await log_audit(db, ctx, action="guard.route_assigned", resource_type="patrol_route_assignment", resource_id=item.id,
                    organization_id=item.organization_id, after={
                        "employee_id": str(item.employee_id) if item.employee_id else None,
                        "planned_start": start.isoformat(), "planned_end": end.isoformat(),
                    }, request=request)
    return item


async def reassignment_options(db, ctx, assignment_id):
    item = await _get_route_assignment(db, ctx, assignment_id, manage=True)
    ctx.assert_read_only()
    if item.finalized_at or not item.planned_start or not item.planned_end or not item.shift_id:
        raise ConflictError("Putaran ini sudah ditutup atau tidak memiliki jadwal lengkap.")
    office = await _get_office(db, ctx, item.office_id)
    shift = await db.get(Shift, item.shift_id)
    _round_window(item.duty_date, shift, office, item.planned_start, item.planned_end)
    options = []
    for worker in await _published_shift_options(db, office, item.duty_date):
        if worker.shift_id != item.shift_id or worker.employee_id == item.employee_id:
            continue
        try:
            await _validate_patrol_worker(
                db, office, worker.employee_id, item.duty_date, item.planned_start, item.planned_end,
                exclude=item.id, lock=False,
            )
        except ConflictError:
            continue
        options.append({"id": worker.employee_id, "name": worker.full_name})
    return {"employee_id": item.employee_id, "workers": options}


async def manageable_rounds(db, ctx, duty_date):
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Pergantian petugas memerlukan akses operasional.")
    rounds = await list_route_assignments(db, ctx, office_id=None, duty_date=duty_date)
    offices = {office.id: office for office in await db.scalars(select(Office).where(
        Office.id.in_({row["office_id"] for row in rounds}),
    ))}
    return [
        {
            **row, "office_name": offices[row["office_id"]].name,
            "planned_start": row["planned_start"].astimezone(_timezone(offices[row["office_id"]])),
            "planned_end": row["planned_end"].astimezone(_timezone(offices[row["office_id"]])),
        }
        for row in rounds
        if ctx.can_access_office(row["organization_id"], row["office_id"])
        and row["office_id"] in offices and not row["finalized_at"] and row["shift_id"]
        and row["planned_start"] and row["planned_end"] and row["planned_end"] > _now()
    ]


async def reassign_route(db, ctx, assignment_id, payload, request):
    ctx.assert_read_only()
    item = await _get_route_assignment(db, ctx, assignment_id, manage=True, lock=True)
    if item.finalized_at or item.employee_id != payload.expected_employee_id:
        raise ConflictError("Putaran sudah berubah atau difinalisasi.")
    reason = payload.reason.strip()
    if len(reason) < 3 or item.employee_id == payload.employee_id:
        raise ValidationError("Pilih petugas baru dan isi alasan.")
    office = await db.get(Office, item.office_id)
    options = await _published_shift_options(db, office, item.duty_date, lock=True)
    eligible = next((entry for entry in options
                     if entry.employee_id == payload.employee_id and entry.shift_id == item.shift_id), None)
    if eligible is None or item.planned_start is None or item.planned_end is None:
        raise ValidationError("Pengganti harus terjadwal dalam shift putaran ini.")
    shift = await db.get(Shift, eligible.shift_id)
    start, end = _round_window(item.duty_date, shift, office, item.planned_start, item.planned_end)
    await _validate_patrol_worker(db, office, payload.employee_id, item.duty_date, start, end, exclude=item.id)
    previous = await db.get(Employee, item.employee_id) if item.employee_id else None
    replacement = await db.get(Employee, payload.employee_id)
    change = {
        "previous_employee_id": str(item.employee_id) if item.employee_id else None,
        "previous_employee_name": previous.full_name if previous else None,
        "employee_id": str(replacement.id), "employee_name": replacement.full_name,
        "reason": reason, "changed_at": _now().isoformat(), "changed_by": str(ctx.user.id),
    }
    item.employee_id = replacement.id
    item.roster_assignment_id = None
    item.reassignment_history = [*item.reassignment_history, change]
    await log_audit(db, ctx, action="guard.route_reassigned", resource_type="patrol_route_assignment",
                    resource_id=item.id, organization_id=item.organization_id, after=change, request=request)
    return item


async def create_post_duty(db, ctx, payload, request):
    if not (ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Penugasan Jaga Pos memerlukan akses operasional.")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    post = await db.get(RosterPost, payload.post_id)
    if (not post or post.office_id != office.id or post.organization_id != office.organization_id
        or post.service_line != "security" or post.status != "active"):
        raise ValidationError("Pilih pos Security aktif di lokasi ini.")
    options = await _published_shift_options(db, office, payload.duty_date, lock=True)
    if not any(row.employee_id == payload.employee_id and row.shift_id == payload.shift_id for row in options):
        raise ValidationError("Petugas harus terjadwal dalam shift di lokasi ini.")
    shift = await db.get(Shift, payload.shift_id)
    start, end = _round_window(payload.duty_date, shift, office, payload.planned_start, payload.planned_end)
    await _validate_patrol_worker(db, office, payload.employee_id, payload.duty_date, start, end)
    from app.services.qualifications import require_for_duty
    await require_for_duty(db, office.organization_id, payload.employee_id, "security", office.id, post.id, payload.duty_date)
    duty = RosterAssignment(
        organization_id=office.organization_id, office_id=office.id, post_id=post.id,
        employee_id=payload.employee_id, shift_id=shift.id, service_line="security", duty_date=payload.duty_date,
        planned_start=start, planned_end=end, source="patrol_post", created_by=ctx.user.id,
    )
    db.add(duty)
    await db.flush()
    await log_audit(db, ctx, action="guard.post_duty_assigned", resource_type="roster_assignment",
                    resource_id=duty.id, organization_id=office.organization_id,
                    after={"post_id": str(post.id), "employee_id": str(payload.employee_id)}, request=request)
    return duty


async def shift_operations(db, ctx, office_id, duty_date):
    if not (ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Pemantauan shift memerlukan akses operasional.")
    office = await _get_office(db, ctx, office_id)
    schedule = await list_security_schedule(db, ctx, office_id=office.id, duty_date=duty_date)
    week = await db.scalar(_week_query(office, _week_start_for(duty_date)))
    rounds = await list_route_assignments(db, ctx, office_id=office.id, duty_date=duty_date)
    on_roster = {(row.employee_id, row.shift_id): row for row in schedule}
    now = _now()
    attention = {}
    for row in rounds:
        if row["finalized_at"] or not row["planned_end"] or row["planned_end"] <= now:
            continue
        worker = row["employee_id"]
        flags = []
        if not worker:
            flags.append("needs_worker")
        else:
            shift = on_roster.get((worker, row["shift_id"]))
            if shift is None:
                flags.append("roster_changed")
            else:
                shift_start, shift_end = _window(duty_date, shift, _timezone(office))
                if row["planned_start"] < shift_start or row["planned_end"] > shift_end:
                    flags.append("roster_changed")
            if await _patrol_post_conflict(db, office, worker, row["planned_start"], row["planned_end"]):
                flags.append("post_conflict")
        if flags:
            attention[str(row["id"])] = flags
    posts = (await db.execute(select(RosterPost.id, RosterPost.name).where(
        RosterPost.office_id == office.id, RosterPost.organization_id == office.organization_id,
        RosterPost.service_line == "security", RosterPost.status == "active",
    ).order_by(RosterPost.name))).mappings().all()
    duties = (await db.execute(select(
        RosterAssignment.id, RosterAssignment.shift_id, RosterAssignment.status, RosterAssignment.planned_start,
        RosterAssignment.planned_end, Employee.full_name.label("employee_name"), RosterPost.name.label("post_name"),
    ).join(Employee, Employee.id == RosterAssignment.employee_id)
      .join(RosterPost, RosterPost.id == RosterAssignment.post_id)
      .where(RosterAssignment.office_id == office.id, RosterAssignment.organization_id == office.organization_id,
             RosterAssignment.source == "patrol_post", RosterAssignment.duty_date == duty_date,
             RosterAssignment.status.not_in(("replaced", "cancelled", "missed")))
      .order_by(RosterAssignment.planned_start, Employee.full_name))).mappings().all()
    return dict(office_name=office.name, timezone=_timezone(office).key,
                schedule=[dict(row._mapping) for row in schedule], posts=[dict(row) for row in posts],
                post_duties=[dict(row) for row in duties],
                rounds=rounds, attention=attention,
                patrol_draft_published_at=week.patrol_draft_published_at if week else None)


def _round_copy_key(route_id, start, end, worker_id):
    return route_id, start, end, worker_id


async def preview_patrol_pattern(db, ctx, payload):
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Patrol route management permission required")
    office = await _get_office(db, ctx, payload.office_id)
    workers = [row for row in await _published_shift_options(db, office, payload.target_date)
               if row.shift_id == payload.target_shift_id]
    if not workers:
        raise ValidationError("Shift tujuan harus terbit dan memiliki jadwal Security.")
    source_shift = await db.get(Shift, payload.source_shift_id)
    target_shift = await db.get(Shift, payload.target_shift_id)
    if not source_shift or source_shift.office_id != office.id or source_shift.status != "active" or source_shift.organization_id != office.organization_id:
        raise ValidationError("Shift sumber tidak tersedia di organisasi ini.")
    tz = _timezone(office)
    source_start, _ = _window(payload.source_date, source_shift, tz)
    target_start, target_end = _window(payload.target_date, target_shift, tz)
    source = [row for row in await list_route_assignments(db, ctx, office_id=office.id, duty_date=payload.source_date)
              if row["shift_id"] == source_shift.id and row["planned_start"] is not None]
    if len(source) > 100:
        raise ValidationError("Pola berisi lebih dari 100 putaran.")
    destination = await list_route_assignments(db, ctx, office_id=office.id, duty_date=payload.target_date)
    existing = {_round_copy_key(row["route_id"], row["planned_start"], row["planned_end"], row["employee_id"])
                for row in destination}
    eligible = {row.employee_id for row in workers}
    ready = {route.id for route, count in await list_routes(db, ctx, office_id=office.id)
             if route.status == "active" and count > 0}
    items = []
    for row in source:
        start = target_start + (row["planned_start"].astimezone(tz) - source_start)
        end = start + (row["planned_end"] - row["planned_start"])
        worker_id = row["employee_id"] if row["employee_id"] in eligible else None
        reason = None
        if row["route_id"] not in ready:
            reason = "Rute belum siap."
        elif start < target_start or end > target_end:
            reason = "Jam putaran di luar shift tujuan."
        items.append(dict(source_id=row["id"], route_id=row["route_id"], route_name=row["route_name"],
                          planned_start=start, planned_end=end, employee_id=worker_id, blocked_reason=reason,
                          already_exists=_round_copy_key(row["route_id"], start, end, worker_id) in existing))
    preview_token = hashlib.sha256(json.dumps(items, default=str, sort_keys=True).encode()).hexdigest()
    return dict(rounds=items, workers=[dict(row._mapping) for row in workers], preview_token=preview_token), existing


async def copy_patrol_pattern(db, ctx, payload, request=None):
    ctx.assert_read_only()
    preview, existing = await preview_patrol_pattern(db, ctx, payload)
    if not compare_digest(preview["preview_token"], payload.preview_token):
        raise ConflictError("Pola atau jadwal tujuan berubah. Muat ulang pratinjau.")
    if payload.workers.keys() - {row["source_id"] for row in preview["rounds"]}:
        raise ValidationError("Putaran pilihan tidak ada pada pola sumber.")
    allowed = {row["employee_id"] for row in preview["workers"]}
    copied, skipped = [], []
    # Lock routes in a stable order before the shared destination week is locked.
    routes = {row["route_id"] for row in preview["rounds"] if row["source_id"] in payload.workers}
    await db.execute(select(PatrolRoute.id).where(PatrolRoute.id.in_(routes)).order_by(PatrolRoute.id).with_for_update())
    for row in preview["rounds"]:
        source_id = row["source_id"]
        if source_id not in payload.workers:
            continue
        worker = payload.workers[source_id]
        key = _round_copy_key(row["route_id"], row["planned_start"], row["planned_end"], worker)
        reason = row["blocked_reason"]
        if key in existing:
            reason = "Putaran tujuan sudah ada."
        elif worker is not None and worker not in allowed:
            reason = "Petugas tidak terjadwal pada shift tujuan."
        if not reason:
            data = PatrolRouteAssignmentCreate(
                route_id=row["route_id"], duty_date=payload.target_date, shift_id=payload.target_shift_id,
                employee_id=worker, planned_start=row["planned_start"], planned_end=row["planned_end"],
            )
            try:
                async with db.begin_nested():
                    item = await create_route_assignment(db, ctx, data, request=request)
                existing.add(key)
                copied.append(dict(source_id=source_id, assignment_id=item.id))
            except (ConflictError, ValidationError) as exc:
                reason = str(exc.detail)
        if reason:
            skipped.append(dict(source_id=source_id, route_name=row["route_name"], reason=reason))
    return dict(copied=copied, skipped=skipped)


async def patrol_exceptions(db, ctx, *, office_id, duty_date):
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Pemantauan shift memerlukan akses operasional.")
    rows = await list_route_assignments(db, ctx, office_id=office_id, duty_date=duty_date)
    offices = {office.id: office.name for office in await db.scalars(
        select(Office).where(Office.id.in_({row["office_id"] for row in rows})),
    )}
    first_scans = dict((await db.execute(select(
        PatrolScan.route_assignment_id, func.min(PatrolScan.scanned_at),
    ).where(PatrolScan.route_assignment_id.in_([row["id"] for row in rows]),
            PatrolScan.verification_status.in_(PROGRESS_SCAN_STATUSES))
      .group_by(PatrolScan.route_assignment_id))).all())
    now = _now()
    results = []
    for row in rows:
        flags = []
        if row["planned_start"]:
            deadline = min(row["planned_start"] + timedelta(minutes=5), row["planned_end"] or now)
            observed_start = first_scans.get(row["id"], now)
            if observed_start > deadline and now > deadline:
                flags.append("late")
        if row["skipped_count"]:
            flags.append("skipped")
        if row["reassignment_history"]:
            flags.append("reassigned")
        if row["planned_end"] and row["planned_end"] <= now and row["employee_id"] and not row["finalized_at"]:
            flags.append("needs_review")
        if flags:
            results.append(dict(**row, office_name=offices.get(row["office_id"]), exceptions=flags))
    return results


async def list_route_assignments(
    db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, duty_date: date | None,
    date_to: date | None = None, shift_id: UUID | None = None, client_id: UUID | None = None,
):
    stmt = (
        select(
            PatrolRouteAssignment,
            PatrolRoute.name.label("route_name"),
            PatrolRoute.code.label("route_code"),
            Employee.full_name.label("employee_name"),
            Employee.employee_number,
        )
        .join(PatrolRoute, PatrolRoute.id == PatrolRouteAssignment.route_id)
        .outerjoin(Employee, Employee.id == PatrolRouteAssignment.employee_id)
    )
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(
            PatrolRouteAssignment.organization_id == office.organization_id,
            PatrolRouteAssignment.office_id == office.id,
        )
    elif not ctx.is_super_admin:
        stmt = stmt.where(PatrolRouteAssignment.organization_id.in_(ctx.organization_ids))
        if not (ctx.roles & READ_ALL_ROLES):
            allowed = ctx.office_ids or ctx.employee_office_ids
            if not allowed:
                return []
            stmt = stmt.where(PatrolRouteAssignment.office_id.in_(allowed))
    if client_id:
        stmt = stmt.where(_client_covers(client_id, PatrolRouteAssignment, PatrolRouteAssignment.duty_date))
    if date_to and duty_date:
        stmt = stmt.where(PatrolRouteAssignment.duty_date.between(duty_date, date_to))
    elif duty_date:
        stmt = stmt.where(PatrolRouteAssignment.duty_date == duty_date)
    if shift_id:
        stmt = stmt.where(PatrolRouteAssignment.shift_id == shift_id)
    rows = (await db.execute(
        stmt.order_by(
            PatrolRouteAssignment.duty_date.desc(),
            PatrolRouteAssignment.planned_start.asc().nulls_last(),
            Employee.full_name.asc(),
        )
    )).all()
    assignment_ids = [row[0].id for row in rows]
    scan_ids = {}
    for assignment_id, checkpoint_id in (await db.execute(select(
        PatrolScan.route_assignment_id, PatrolScan.checkpoint_id,
    ).where(PatrolScan.route_assignment_id.in_(assignment_ids),
            PatrolScan.verification_status.in_(PROGRESS_SCAN_STATUSES)).distinct())).all():
        scan_ids.setdefault(assignment_id, set()).add(checkpoint_id)
    skipped_ids = {}
    for skip in await db.scalars(select(PatrolRouteSkip).where(PatrolRouteSkip.route_assignment_id.in_(assignment_ids))):
        skipped_ids.setdefault(skip.route_assignment_id, set()).add(skip.checkpoint_id)
    results = []
    for assignment, route_name, route_code, employee_name, employee_number in rows:
        snapshot_ids = {UUID(point["id"]) for point in assignment.checkpoint_snapshot}
        scanned = scan_ids.get(assignment.id, set())
        if assignment.planned_start is None and assignment.employee_id is not None:
            scanned = scanned | await _legacy_scan_ids(db, assignment)
        results.append(
        {
            "id": assignment.id,
            "organization_id": assignment.organization_id,
            "office_id": assignment.office_id,
            "route_id": assignment.route_id,
            "employee_id": assignment.employee_id,
            "shift_id": assignment.shift_id,
            "reassignment_history": assignment.reassignment_history if ctx.roles & COMMAND_ROLES else [],
            "route_name": route_name,
            "route_code": route_code,
            "employee_name": employee_name,
            "employee_number": employee_number,
            "roster_assignment_id": assignment.roster_assignment_id,
            "duty_date": assignment.duty_date,
            "created_at": assignment.created_at,
            "planned_start": assignment.planned_start, "planned_end": assignment.planned_end,
            "finalized_at": assignment.finalized_at, "finalized_by": assignment.finalized_by, "checkpoint_total": len(snapshot_ids),
            "scanned_count": len(snapshot_ids & scanned),
            "skipped_count": len(snapshot_ids & (skipped_ids.get(assignment.id, set()) - scanned)),
        }
        )
    return results


async def _get_route_assignment(db: AsyncSession, ctx: TenantContext, assignment_id: UUID, *, manage: bool = False, lock: bool = False) -> PatrolRouteAssignment:
    assignment = await db.get(PatrolRouteAssignment, assignment_id, with_for_update=lock)
    if assignment is None:
        raise NotFoundError("Patrol route assignment not found")
    ctx.assert_org_access(assignment.organization_id)
    if not ctx.can_access_office(assignment.organization_id, assignment.office_id):
        raise ForbiddenError("Office scope required")
    if manage and not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES):
        raise ForbiddenError("Patrol route management permission required")
    return assignment


async def create_route_skip(db: AsyncSession, ctx: TenantContext, payload, request=None) -> PatrolRouteSkip:
    assignment = await _get_route_assignment(db, ctx, payload.route_assignment_id, manage=True, lock=True)
    ctx.assert_read_only()
    if assignment.finalized_at:
        raise ConflictError("Penugasan sudah difinalisasi.")
    points = (await _progress(db, assignment))["checkpoints"]
    point = next((item for item in points if item["id"] == str(payload.checkpoint_id)), None)
    if not point:
        raise ValidationError("Checkpoint bukan bagian dari penugasan ini.")
    if point["status"] == "scanned":
        raise ConflictError("Checkpoint sudah dipindai.")
    if payload.reason == "technical" and len((payload.note or "").strip()) < 3:
        raise ValidationError("Jelaskan kendala teknis atau kerusakan QR.")
    existing = await db.scalar(
        select(PatrolRouteSkip.id).where(
            PatrolRouteSkip.route_assignment_id == assignment.id,
            PatrolRouteSkip.checkpoint_id == payload.checkpoint_id,
        )
    )
    if existing is not None:
        raise ConflictError("Checkpoint already recorded as skipped")
    item = PatrolRouteSkip(
        organization_id=assignment.organization_id,
        office_id=assignment.office_id,
        route_id=assignment.route_id,
        route_assignment_id=assignment.id,
        checkpoint_id=payload.checkpoint_id,
        reason=payload.reason,
        note=payload.note.strip() if payload.note else None,
        created_by=ctx.user.id,
    )
    db.add(item)
    try:
        await db.flush()
    except Exception as exc:
        await db.rollback()
        raise ConflictError("Checkpoint already recorded as skipped") from exc
    route = await db.get(PatrolRoute, assignment.route_id)
    checkpoint = await db.get(GuardCheckpoint, item.checkpoint_id)
    employee = await db.get(Employee, assignment.employee_id)
    await log_audit(
        db,
        ctx,
        action="guard.route_checkpoint_skipped",
        resource_type="patrol_route",
        resource_id=assignment.route_id,
        after={
            "route_name": route.name if route else None,
            "route_code": route.code if route else None,
            "checkpoint_name": checkpoint.name if checkpoint else None,
            "checkpoint_code": checkpoint.code if checkpoint else None,
            "checkpoint_id": str(item.checkpoint_id),
            "employee_name": employee.full_name if employee else None,
            "employee_number": employee.employee_number if employee else None,
            "duty_date": assignment.duty_date.isoformat(),
            "reason": item.reason,
            "note": item.note,
        },
        request=request,
    )
    return item


async def list_route_skips(db: AsyncSession, ctx: TenantContext, *, route_assignment_id: UUID) -> list[PatrolRouteSkip]:
    assignment = await _get_route_assignment(db, ctx, route_assignment_id)
    rows = (await db.scalars(
        select(PatrolRouteSkip)
        .where(PatrolRouteSkip.route_assignment_id == assignment.id)
        .order_by(PatrolRouteSkip.created_at)
    )).all()
    return list(rows)


async def finalize_route(db: AsyncSession, ctx: TenantContext, route_assignment_id: UUID, preview_token: str, request=None):
    assignment = await _get_route_assignment(db, ctx, route_assignment_id, manage=True, lock=True)
    ctx.assert_read_only()
    if assignment.employee_id is None:
        raise ConflictError("Putaran belum memiliki petugas.")
    if assignment.finalized_at is not None:
        raise ConflictError("Route assignment already finalized")
    if await db.scalar(select(PatrolScan.id).where(
        PatrolScan.route_assignment_id == assignment.id, PatrolScan.verification_status == "pending_review",
    ).limit(1)):
        raise ConflictError("Tinjau scan checkpoint yang tertunda sebelum finalisasi.")
    progress = await _progress(db, assignment)
    if progress["preview_token"] != preview_token:
        raise ConflictError("Progres berubah. Tinjau hasil terbaru sebelum finalisasi.")
    checkpoint_ids = [UUID(point["id"]) for point in progress["checkpoints"] if point["status"] == "missing"]
    recorded = []
    for checkpoint_id in checkpoint_ids:
        recorded.append(PatrolRouteSkip(
            organization_id=assignment.organization_id,
            office_id=assignment.office_id,
            route_id=assignment.route_id,
            route_assignment_id=assignment.id,
            checkpoint_id=checkpoint_id,
            reason="not_scanned",
            created_by=ctx.user.id,
        ))
    db.add_all(recorded)
    assignment.finalized_at = _now()
    assignment.finalized_by = ctx.user.id
    await db.flush()
    await log_audit(db, ctx, action="guard.route_finalized", resource_type="patrol_route", resource_id=assignment.route_id, after={"route_assignment_id": str(assignment.id), "recorded_skips": len(recorded)}, request=request)
    return assignment, recorded


async def my_route(db: AsyncSession, ctx: TenantContext, *, duty_date: date, active: bool = False):
    if ctx.employee_id is None:
        raise ForbiddenError("Employee context required")
    base = select(PatrolRouteAssignment).where(
        PatrolRouteAssignment.organization_id == ctx.organization_id,
        PatrolRouteAssignment.employee_id == ctx.employee_id,
    )
    assigned = None
    if active:
        now = _now()
        assigned = await db.scalar(base.where(
            PatrolRouteAssignment.planned_start <= now, PatrolRouteAssignment.planned_end > now,
        ).order_by(PatrolRouteAssignment.planned_start.desc()).limit(1))
    if assigned is None:
        assigned = await db.scalar(base.where(PatrolRouteAssignment.duty_date == duty_date)
                                   .order_by(PatrolRouteAssignment.planned_start).limit(1))
    if assigned is None:
        raise NotFoundError("No patrol route assigned for this duty date")
    return await _mobile_round(db, ctx, assigned)


async def my_rounds(db: AsyncSession, ctx: TenantContext, *, duty_date: date):
    if ctx.employee_id is None:
        raise ForbiddenError("Employee context required")
    rows = await db.scalars(select(PatrolRouteAssignment).where(
        PatrolRouteAssignment.organization_id == ctx.organization_id,
        PatrolRouteAssignment.employee_id == ctx.employee_id,
        or_(PatrolRouteAssignment.duty_date == duty_date,
            and_(PatrolRouteAssignment.duty_date == duty_date - timedelta(days=1),
                 PatrolRouteAssignment.planned_end > _now())),
    ).order_by(PatrolRouteAssignment.planned_start, PatrolRouteAssignment.id))
    return [await _mobile_round(db, ctx, row) for row in rows
            if ctx.can_access_office(row.organization_id, row.office_id)]


async def _mobile_round(db, ctx, assigned):
    route = await db.get(PatrolRoute, assigned.route_id)
    if not ctx.can_access_office(assigned.organization_id, assigned.office_id):
        raise ForbiddenError("Office scope required")
    progress = await _progress(db, assigned)
    points = [SimpleNamespace(checkpoint_id=UUID(item["id"]), position=item["position"],
                              name=item["name"], code=item["code"], rules=item.get("rules", {})) for item in assigned.checkpoint_snapshot]
    skips = list((await db.scalars(select(PatrolRouteSkip).where(
        PatrolRouteSkip.route_assignment_id == assigned.id,
    ).order_by(PatrolRouteSkip.created_at))).all())
    scanned_ids = [UUID(point["id"]) for point in progress["checkpoints"] if point["status"] == "scanned"]
    return assigned, route, points, skips, scanned_ids


async def _scan_assignment(db, ctx, checkpoint, payload):
    if payload.scanned_at.utcoffset() is None:
        raise ValidationError("Waktu scan harus menyertakan zona waktu.")
    if payload.scanned_at > _now() + timedelta(minutes=5):
        raise ValidationError("Waktu scan lebih maju dari waktu server.")
    base = select(PatrolRouteAssignment).where(
        PatrolRouteAssignment.organization_id == ctx.organization_id,
        PatrolRouteAssignment.employee_id == ctx.employee_id,
        PatrolRouteAssignment.office_id == checkpoint.office_id,
    )
    if payload.route_assignment_id:
        candidates = (await db.scalars(base.where(PatrolRouteAssignment.id == payload.route_assignment_id)
                                      .with_for_update())).all()
    else:
        candidates = (await db.scalars(base.where(
            or_(
                and_(PatrolRouteAssignment.planned_start <= payload.scanned_at,
                     PatrolRouteAssignment.planned_end > payload.scanned_at),
                and_(PatrolRouteAssignment.planned_start.is_(None),
                     PatrolRouteAssignment.duty_date.between(
                         payload.scanned_at.date() - timedelta(days=1),
                         payload.scanned_at.date() + timedelta(days=1))),
            ),
        ).order_by(PatrolRouteAssignment.planned_start.desc().nulls_last()).with_for_update())).all()
    matching = []
    for assignment in candidates:
        start, end = await _assignment_window(db, assignment)
        if start <= payload.scanned_at < end and any(
            point["id"] == str(checkpoint.id) for point in assignment.checkpoint_snapshot
        ):
            matching.append(assignment)
    if len(matching) > 1:
        raise ConflictError("Pilih penugasan untuk scan pada shift yang bertumpuk.")
    if not matching:
        if payload.route_assignment_id:
            raise ValidationError("Scan tidak sesuai dengan lokasi, checkpoint, atau jam penugasan.")
        return None
    if matching[0].finalized_at:
        raise ConflictError("Patroli sudah difinalisasi.")
    return matching[0]


async def scan_checkpoint(db: AsyncSession, ctx: TenantContext, payload, request=None) -> tuple[PatrolScan, bool]:
    if ctx.employee_id is None:
        raise ForbiddenError("Employee context required")
    await db.scalar(select(Employee.id).where(Employee.id == ctx.employee_id,
                    Employee.organization_id == ctx.organization_id).with_for_update())
    digest = fingerprint("scan", payload)
    existing = await db.scalar(select(PatrolScan).where(
        PatrolScan.organization_id == ctx.organization_id, PatrolScan.employee_id == ctx.employee_id,
        PatrolScan.idempotency_key == payload.idempotency_key))
    if existing:
        if existing.office_id and not ctx.can_access_office(ctx.organization_id, existing.office_id):
            raise ForbiddenError("Office scope required")
        if (existing.metadata_json or {}).get("_request_digest") != digest:
            raise ConflictError("Kunci sudah digunakan atau transaksi lama perlu diperiksa.")
        return existing, True

    checkpoint = await db.get(GuardCheckpoint, payload.checkpoint_id)
    if checkpoint is None or checkpoint.organization_id != ctx.organization_id or checkpoint.status != "active":
        raise NotFoundError("Checkpoint not found")
    if not ctx.can_access_office(ctx.organization_id, checkpoint.office_id):
        raise ForbiddenError("Office scope required")

    token_hash = _hash_token(payload.scan_token)
    expected = checkpoint.qr_token_hash if payload.scan_method == "qr" else checkpoint.nfc_token_hash
    if not expected or token_hash != expected:
        raise ValidationError("Invalid checkpoint token")

    assignment = await _scan_assignment(db, ctx, checkpoint, payload)
    if assignment:
        point = next(p for p in assignment.checkpoint_snapshot if p["id"] == str(checkpoint.id))
        if point.get("rules"):
            checkpoint = SimpleNamespace(id=checkpoint.id, office_id=checkpoint.office_id,
                                         code=point["code"], **point["rules"])
    indoor = checkpoint.verification_method == "qr_primary"
    if indoor and payload.scan_method != "qr":
        raise ValidationError("Checkpoint indoor harus dipindai dengan QR.")
    gps_available = all(value is not None for value in (
        payload.latitude, payload.longitude, payload.gps_accuracy_meters,
    ))
    if not indoor and not gps_available:
        raise ValidationError("Lokasi GPS wajib untuk checkpoint QR + GPS.")
    geo = {"status": "gps_unavailable" if not gps_available else "no_reference", "distance_meters": None}
    if gps_available and checkpoint.latitude is not None:
        geo = await _checkpoint_geofence(
            db, checkpoint=checkpoint, latitude=payload.latitude, longitude=payload.longitude,
            gps_accuracy_meters=payload.gps_accuracy_meters,
        )
    if not indoor:
        if geo["status"] == "outside":
            raise ValidationError("Checkpoint scan is outside allowed geofence")
        if geo["status"] == "poor_accuracy":
            raise ValidationError("GPS accuracy is too poor for checkpoint scan")

    if indoor:
        if assignment is None:
            raise ValidationError("Checkpoint indoor harus termasuk dalam putaran patroli yang ditugaskan.")
        disputed = set(await db.scalars(select(PatrolScan.verification_status).where(
            PatrolScan.route_assignment_id == assignment.id, PatrolScan.checkpoint_id == checkpoint.id,
            PatrolScan.verification_status.in_(("pending_review", "rejected")),
        )))
        if "pending_review" in disputed or ("rejected" in disputed and geo["status"] != "inside"):
            raise ConflictError("Scan sebelumnya memerlukan keputusan pengelola atau pemindaian ulang dengan GPS di dalam radius.")
    verification = "gps_verified"
    if indoor and geo["status"] != "inside":
        verification = "pending_review" if geo["status"] == "outside" else "qr_verified"
    office = await db.get(Office, checkpoint.office_id)
    photo_day = site_date(payload.scanned_at, office.timezone if office else None)
    if checkpoint.requires_scan_photo and not (payload.photo_object_key or payload.photo_base64):
        raise ValidationError("Ambil foto checkpoint dari kamera aplikasi sebelum mengirim scan.")
    photo_bytes = photo_ct = photo_key = photo_sha = None
    photo_size = None
    photo_backend = None
    target = None
    photo_profile_id = None
    if payload.photo_object_key:
        if (
            not payload.photo_storage_profile_id
            or payload.photo_byte_size is None
            or not payload.photo_sha256
        ):
            raise ValidationError("Direct upload metadata is incomplete")
        try:
            event_uuid = UUID(payload.idempotency_key)
        except ValueError as exc:
            raise ValidationError("idempotency_key must be a UUID for direct uploads") from exc
        metadata = await verify_direct_upload(
            db, expected_sha256=payload.photo_sha256,
            organization_id=ctx.organization_id,
            category="patrol",
            event_uuid=event_uuid,
            captured_date=payload.scanned_at.date(),
            operational_date=photo_day,
            object_key=payload.photo_object_key,
            storage_profile_id=payload.photo_storage_profile_id,
            byte_size=payload.photo_byte_size,
        )
        photo_backend = "s3"
        photo_profile_id = UUID(metadata["storage_profile_id"])
        photo_key = metadata["storage_key"]
        photo_size = metadata["byte_size"]
        photo_sha = payload.photo_sha256
        photo_ct = "image/jpeg"
    elif payload.photo_base64:
        photo_bytes, photo_ct = decode_operational_photo(payload.photo_base64)
        photo_sha = hashlib.sha256(photo_bytes).hexdigest()
        photo_size = len(photo_bytes)
        photo_key = server_photo_key(
            ctx.organization_id, "patrol", photo_day,
            identity=("checkpoint", str(checkpoint.id), str(ctx.employee_id), payload.idempotency_key),
            content_type=photo_ct or "image/jpeg",
        )
        target = await get_active_target(db)
        photo_backend = put_storage_bytes(
            target,
            storage_key=photo_key,
            data=photo_bytes,
            content_type=photo_ct or "image/jpeg",
        )

    scan = PatrolScan(
        organization_id=ctx.organization_id,
        office_id=checkpoint.office_id,
        checkpoint_id=checkpoint.id,
        employee_id=ctx.employee_id,
        route_assignment_id=assignment.id if assignment else None,
        scan_method=payload.scan_method,
        finding_status=payload.finding_status,
        incident_status="open" if payload.finding_status == "incident" else None,
        incident_priority="normal" if payload.finding_status == "incident" else None,
        note=payload.note,
        photo_storage_backend=photo_backend,
        photo_storage_profile_id=photo_profile_id or (target.profile_id if target else None),
        photo_storage_key=photo_key if photo_backend else None,
        photo_content_type=photo_ct,
        photo_byte_size=photo_size,
        photo_sha256=photo_sha,
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy_meters=payload.gps_accuracy_meters,
        distance_meters=geo["distance_meters"],
        geofence_status=geo["status"],
        verification_status=verification,
        scanned_at=payload.scanned_at,
        server_received_at=_now(),
        idempotency_key=payload.idempotency_key,
        metadata_json={"checkpoint_code": checkpoint.code, "_request_digest": digest},
    )
    db.add(scan)
    await db.flush()
    await log_audit(db, ctx, action="guard.patrol_scan_created", resource_type="patrol_scan", resource_id=scan.id, after={"checkpoint_id": str(checkpoint.id), "finding_status": scan.finding_status, "geofence_status": scan.geofence_status}, request=request)
    return scan, False


async def review_checkpoint_scan(db, ctx, scan_id, payload, request=None):
    ctx.assert_read_only()
    scan = await db.get(PatrolScan, scan_id)
    if scan is None or scan.route_assignment_id is None:
        raise NotFoundError("Scan penugasan tidak ditemukan.")
    assignment = await _get_route_assignment(db, ctx, scan.route_assignment_id, manage=True, lock=True)
    await db.refresh(scan, with_for_update=True)
    if assignment.finalized_at or scan.verification_status != "pending_review":
        raise ConflictError("Scan sudah diputuskan atau putaran sudah difinalisasi.")
    if scan.employee_id == ctx.employee_id:
        raise ForbiddenError("Pemindai tidak dapat meninjau scan sendiri.")
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise ValidationError("Isi alasan tinjauan.")
    scan.verification_status = "approved" if payload.decision == "approve" else "rejected"
    await log_audit(db, ctx, action="guard.patrol_scan_reviewed", resource_type="patrol_scan", resource_id=scan.id,
                    organization_id=assignment.organization_id,
                    after={"decision": scan.verification_status, "reason": reason}, request=request)
    return scan.verification_status


SOS_TERMINAL = {"resolved", "cancelled", "false_alarm"}
SOS_TRANSITIONS = {
    "open": {"acknowledge", "responding", "on_scene", "resolve", "cancel", "false_alarm"},
    "acknowledged": {"responding", "on_scene", "resolve", "cancel", "false_alarm"},
    "responding": {"on_scene", "resolve", "false_alarm"},
    "on_scene": {"resolve", "false_alarm"},
}
SOS_ACTION_STATUS = {
    "acknowledge": "acknowledged",
    "responding": "responding",
    "on_scene": "on_scene",
    "resolve": "resolved",
    "cancel": "cancelled",
    "false_alarm": "false_alarm",
}


def _sos_timeline(event: SosEvent) -> list[dict]:
    timeline = list((event.metadata_json or {}).get("timeline", []))
    return [t for t in timeline if isinstance(t, dict)]


def _append_sos_timeline(event: SosEvent, *, action: str, actor_user_id: UUID | None, actor_role: str | None, reason: str | None = None, status: str | None = None) -> None:
    meta = dict(event.metadata_json or {})
    timeline = _sos_timeline(event)
    timeline.append({
        "at": _now().isoformat(),
        "action": action,
        "status": status or event.status,
        "actor_user_id": str(actor_user_id) if actor_user_id else None,
        "actor_role": actor_role,
        "reason": reason,
    })
    meta["timeline"] = timeline[-100:]
    event.metadata_json = meta


def _actor_command_role(ctx: TenantContext) -> str | None:
    for role in ("super_admin", "hr_admin", "office_admin", "bujp_admin", "squad_leader", "korlap"):
        if role in ctx.roles:
            return role
    return None


def _ensure_sos_scope(ctx: TenantContext, event: SosEvent) -> None:
    if event.organization_id != ctx.organization_id:
        raise NotFoundError("SOS event not found")
    if event.office_id and not ctx.can_access_office(ctx.organization_id, event.office_id):
        raise ForbiddenError("Office scope required")


def _matches_legacy_sos(event: SosEvent, payload) -> bool:
    # Pre-receipt releases persisted every SOS field but no request digest.
    # Fail closed if the request schema gains a field we cannot compare.
    fields = {
        "office_id", "latitude", "longitude", "gps_accuracy_meters",
        "note", "event_type", "triggered_at", "idempotency_key",
    }
    values = payload.model_dump()
    return values.keys() == fields and all(
        getattr(event, name) == value for name, value in values.items()
    )


async def create_sos(db: AsyncSession, ctx: TenantContext, payload, request=None) -> tuple[SosEvent, bool]:
    if ctx.employee_id is None:
        raise ForbiddenError("Employee context required")
    if await db.scalar(select(Employee.id).where(Employee.id == ctx.employee_id,
            Employee.organization_id == ctx.organization_id, Employee.service_line == "driver")):
        raise ConflictError("Gunakan SOS Driver saat terhubung.")
    await db.scalar(select(Employee.id).where(Employee.id == ctx.employee_id,
                    Employee.organization_id == ctx.organization_id).with_for_update())
    digest = fingerprint("sos", payload)
    existing = await db.scalar(select(SosEvent).where(
        SosEvent.organization_id == ctx.organization_id, SosEvent.employee_id == ctx.employee_id,
        SosEvent.idempotency_key == payload.idempotency_key))
    if existing:
        if existing.office_id and not ctx.can_access_office(ctx.organization_id, existing.office_id):
            raise ForbiddenError("Office scope required")
        metadata = existing.metadata_json or {}
        if "_request_digest" in metadata:
            matches = metadata["_request_digest"] == digest
        else:
            matches = _matches_legacy_sos(existing, payload)
        if not matches:
            raise ConflictError("Kunci sudah digunakan atau transaksi lama perlu diperiksa.")
        return existing, True

    office_id = payload.office_id
    if office_id and not ctx.can_access_office(ctx.organization_id, office_id):
        raise ForbiddenError("Office scope required")
    event = SosEvent(
        organization_id=ctx.organization_id,
        office_id=office_id,
        employee_id=ctx.employee_id,
        status="open",
        severity="critical",
        event_type=getattr(payload, "event_type", "panic") or "panic",
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy_meters=payload.gps_accuracy_meters,
        note=payload.note,
        triggered_at=payload.triggered_at,
        server_received_at=_now(),
        idempotency_key=payload.idempotency_key,
        metadata_json={"timeline": [], "_request_digest": digest},
    )
    db.add(event)
    await db.flush()
    _append_sos_timeline(event, action="created", actor_user_id=ctx.user.id, actor_role="employee", reason=event.note, status="open")

    notif = CommandNotification(
        organization_id=ctx.organization_id,
        office_id=office_id,
        notification_type="sos",
        priority="critical",
        title="SOS Panic Alert",
        body=f"SOS {event.event_type} triggered. Open command center for scoped details.",
        resource_type="sos_event",
        resource_id=event.id,
        payload={"sos_event_id": str(event.id), "office_id": str(office_id) if office_id else None, "status": event.status, "event_type": event.event_type},
    )
    db.add(notif)
    from app.guard.security_worker import page
    await page(db,event)
    await log_audit(db, ctx, action="guard.sos_created", resource_type="sos_event", resource_id=event.id, after={"office_id": str(office_id) if office_id else None, "status": event.status, "event_type": event.event_type}, request=request)
    await db.flush()
    return event, False


async def get_sos(db: AsyncSession, ctx: TenantContext, event_id: UUID) -> SosEvent:
    event = await db.get(SosEvent, event_id)
    if event is None:
        raise NotFoundError("SOS event not found")
    _ensure_sos_scope(ctx, event)
    is_command = bool(ctx.is_super_admin or ctx.roles & COMMAND_ROLES or ctx.is_auditor)
    if not is_command and event.employee_id != ctx.employee_id:
        raise ForbiddenError("SOS event access denied")
    return event


async def list_sos(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, page: int, page_size: int):
    stmt = select(SosEvent).where(SosEvent.organization_id == ctx.organization_id)
    is_command = bool(ctx.is_super_admin or ctx.roles & COMMAND_ROLES or ctx.is_auditor)
    if office_id:
        if not ctx.can_access_office(ctx.organization_id, office_id):
            raise ForbiddenError("Office scope required")
        stmt = stmt.where(SosEvent.office_id == office_id)
    elif not ctx.is_super_admin and not (ctx.roles & READ_ALL_ROLES):
        allowed = ctx.office_ids or ctx.employee_office_ids
        if allowed:
            stmt = stmt.where(SosEvent.office_id.in_(allowed) | SosEvent.office_id.is_(None))
    if not is_command:
        if ctx.employee_id is None:
            raise ForbiddenError("Employee context required")
        stmt = stmt.where(SosEvent.employee_id == ctx.employee_id)
    stmt = stmt.order_by(SosEvent.triggered_at.desc())
    return await paginate(db, stmt, page, page_size)


async def transition_sos(db: AsyncSession, ctx: TenantContext, event_id: UUID, payload, request=None) -> SosEvent:
    event = await get_sos(db, ctx, event_id)
    ctx.assert_read_only()
    await db.refresh(event, with_for_update=True)
    action = payload.action
    if event.status in SOS_TERMINAL:
        raise ConflictError(f"SOS event already {event.status}")
    allowed = SOS_TRANSITIONS.get(event.status, set())
    if action not in allowed:
        raise ConflictError(f"Cannot {action} SOS event in status {event.status}")

    actor_role = _actor_command_role(ctx)
    is_command = bool(ctx.is_super_admin or ctx.roles & COMMAND_ROLES)
    is_owner = ctx.employee_id == event.employee_id

    if action == "cancel":
        if not is_owner:
            raise ForbiddenError("Only the triggering guard can cancel SOS")
        if event.acknowledged_at is not None or event.status != "open":
            raise ConflictError("SOS already acknowledged; command center must resolve it")
        reason = (payload.reason or "").strip()
        if len(reason) < 3:
            raise ValidationError("Cancellation reason is required")
    else:
        if not is_command:
            raise ForbiddenError("Command role required")
        if action in {"resolve", "false_alarm"}:
            reason = (payload.reason or "").strip()
            if len(reason) < 3:
                raise ValidationError("Resolution reason is required")
        else:
            reason = (payload.reason or "").strip() or None

    new_status = SOS_ACTION_STATUS[action]
    old_status = event.status
    now = _now()
    event.status = new_status
    if action in {"acknowledge", "responding", "on_scene"}:
        event.acknowledged_at = event.acknowledged_at or now
        event.acknowledged_by = event.acknowledged_by or ctx.user.id
    if action in {"resolve", "false_alarm", "cancel"}:
        event.resolved_at = now
        event.resolved_by = ctx.user.id
        event.resolution_note = reason
    _append_sos_timeline(event, action=action, actor_user_id=ctx.user.id, actor_role=actor_role or ("employee" if is_owner else None), reason=reason, status=new_status)

    notif = CommandNotification(
        organization_id=event.organization_id,
        office_id=event.office_id,
        notification_type="sos_update",
        priority="critical" if new_status in {"open", "acknowledged", "responding", "on_scene"} else "high",
        title=f"SOS {new_status.replace('_', ' ')}",
        body=f"SOS event {event.id} moved {old_status} -> {new_status}.",
        resource_type="sos_event",
        resource_id=event.id,
        payload={"sos_event_id": str(event.id), "status": new_status, "old_status": old_status, "office_id": str(event.office_id) if event.office_id else None},
    )
    db.add(notif)
    await log_audit(db, ctx, action=f"guard.sos_{action}", resource_type="sos_event", resource_id=event.id, before={"status": old_status}, after={"status": new_status, "reason": reason}, request=request)
    await db.flush()
    return event


def _is_field_notification_reader(ctx: TenantContext) -> bool:
    return EMPLOYEE in ctx.roles and ctx.employee_id is not None and not (ctx.roles & COMMAND_ROLES)


def _visible_leave_notification_ids(ctx: TenantContext):
    own = LeaveRequest.employee_id == ctx.employee_id
    stmt = select(LeaveRequest.id).where(LeaveRequest.organization_id == ctx.organization_id)
    if ctx.employee_id and ctx.roles & DIRECT_REPORT_REVIEW_ROLES:
        reports = select(Employee.id).where(
            Employee.organization_id == ctx.organization_id, Employee.manager_id == ctx.employee_id,
        )
        return stmt.where(or_(own, LeaveRequest.employee_id.in_(reports)))
    return stmt.where(own)


def _location_issue_offices(ctx: TenantContext) -> set[UUID]:
    grants = [
        grant for grant in ctx.grants
        if grant.name in (COMMAND_ROLES | {SUPERVISOR, "office_admin", "bujp_admin"})
        and grant.organization_id in (None, ctx.organization_id)
    ]
    offices = {grant.office_id for grant in grants if grant.office_id}
    if any(grant.office_id is None for grant in grants):
        offices |= ctx.employee_office_ids
    return offices


async def list_notifications(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, page: int, page_size: int):
    field_reader = _is_field_notification_reader(ctx)
    management = ctx.roles & {"hr_admin", "office_admin", "bujp_admin", "supervisor"}
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES or management or ctx.is_auditor or field_reader):
        raise ForbiddenError("Command center access required")
    stmt = select(CommandNotification).where(CommandNotification.organization_id == ctx.organization_id)
    location_issue = CommandNotification.notification_type == "cleaning_location_issue"
    location_scope = CommandNotification.office_id.in_(_location_issue_offices(ctx))
    if office_id:
        if not ctx.can_access_office(ctx.organization_id, office_id):
            raise ForbiddenError("Office scope required")
        stmt = stmt.where(CommandNotification.office_id == office_id)
    elif field_reader:
        allowed = ctx.employee_office_ids
        stmt = stmt.where(
            or_(
                CommandNotification.office_id.in_(allowed),
                and_(location_issue, location_scope),
                and_(
                    CommandNotification.office_id.is_(None),
                    CommandNotification.notification_type == "announcement",
                ),
            )
        )
    elif not ctx.is_super_admin and not (ctx.roles & READ_ALL_ROLES):
        allowed = ctx.office_ids or ctx.employee_office_ids
        if allowed:
            stmt = stmt.where(or_(CommandNotification.office_id.in_(allowed),
                                  CommandNotification.office_id.is_(None),
                                  and_(location_issue, location_scope)))
    if not ctx.can_manage_organization(ctx.organization_id):
        stmt = stmt.where(or_(~location_issue, location_scope))
        stmt = stmt.where(or_(
            CommandNotification.notification_type.notin_(["leave_request", "leave_decision"]),
            CommandNotification.resource_id.in_(_visible_leave_notification_ids(ctx)),
        ))
    stmt = stmt.order_by(CommandNotification.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def ack_notification(db: AsyncSession, ctx: TenantContext, notification_id: UUID, request=None) -> CommandNotification:
    field_reader = _is_field_notification_reader(ctx)
    management = ctx.roles & {"hr_admin", "office_admin", "bujp_admin", "supervisor"}
    if not (ctx.is_super_admin or ctx.roles & COMMAND_ROLES or management or field_reader):
        raise ForbiddenError("Command center access required")
    item = await db.get(CommandNotification, notification_id)
    if (
        item is not None and item.organization_id == ctx.organization_id
        and item.notification_type in {"leave_request", "leave_decision"}
        and not ctx.can_manage_organization(item.organization_id)
    ):
        visible = await db.scalar(_visible_leave_notification_ids(ctx).where(LeaveRequest.id == item.resource_id))
        if visible is None:
            raise ForbiddenError("Leave notification is outside your scope")
    if item is None or item.organization_id != ctx.organization_id:
        raise NotFoundError("Notification not found")
    if item.notification_type == "cleaning_location_issue" and not (
        ctx.can_manage_organization(item.organization_id) or item.office_id in _location_issue_offices(ctx)
    ):
        raise ForbiddenError("Location issue notification is outside your scope")
    if item.office_id is None and field_reader:
        raise ForbiddenError("Office scope required")
    if (item.office_id and item.notification_type != "cleaning_location_issue"
            and not ctx.can_access_office(ctx.organization_id, item.office_id)):
        raise ForbiddenError("Office scope required")
    if item.acknowledged_at is None:
        item.acknowledged_at = _now()
        item.acknowledged_by = ctx.user.id
        await log_audit(db, ctx, action="guard.notification_acknowledged", resource_type="command_notification", resource_id=item.id, request=request)
        await db.flush()
    return item
