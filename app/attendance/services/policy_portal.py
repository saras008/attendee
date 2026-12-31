"""Tenant-scoped policy catalogue, impact estimates and read-only duty simulations."""
from datetime import date, datetime, timedelta, timezone
from uuid import UUID
from collections import defaultdict
from functools import lru_cache

from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select

from app.attendance.schemas import PolicyDraft, PolicyPreview, VersionRules
from app.attendance.services.policy_versions import (
    candidate_versions, effective_layers, lock_organization, merge_rules, select_layers, validate_scope,
)
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import AttendancePolicyVersion as Version
from app.models.entities import (
    AttendanceRecord, AttendanceSession, Employee, EmployeeOffice, OfflineGrant, Office, Organization,
    PolicyNotice, Position, RosterAssignment, Shift,
)
from app.permissions.context import SUPERVISOR
from app.services._utils import snapshot
from app.services.audit_service import log_audit


class Simulation(BaseModel, extra="forbid"):
    assignment_id: UUID
    draft_id: UUID | None = None
    event_type: str = Field(pattern="^(check_in|check_out)$")
    local_time: datetime
    distance: float = Field(ge=0, allow_inf_nan=False)


def access(ctx, org_id):
    ctx.assert_org_access(org_id)
    if ctx.can_manage_organization(org_id):
        return True
    if SUPERVISOR not in ctx.roles or not ctx.employee_id or ctx.is_client_viewer:
        raise ForbiddenError("Policy access denied")
    return False


def visible_offices(ctx):
    return ctx.office_ids or ctx.employee_office_ids


def end_date(row):
    if row.legacy and row.effective_until:
        return row.effective_until - timedelta(days=1)
    return row.effective_until


def state(row, today):
    if (row.workflow or {}).get("archived"):
        return "archived"
    if row.status != "active":
        return row.status
    if end_date(row) and end_date(row) < today:
        return "ended"
    if row.effective_from > today:
        return "scheduled"
    return "active"


async def catalog(db, ctx, org_id):
    manager = access(ctx, org_id)
    org = await db.get(Organization, org_id)
    today = datetime.now(local_zone(org.timezone)).date()
    sites = select(Office).where(Office.organization_id == org_id, Office.deleted_at.is_(None))
    rows = select(Version).where(Version.organization_id == org_id)
    if not manager:
        allowed = visible_offices(ctx)
        if not allowed:
            raise ForbiddenError("No assigned office")
        sites = sites.where(Office.id.in_(allowed))
        rows = candidate_versions(org_id).where(
            or_(Version.office_id.is_(None), Version.office_id.in_(allowed)),
            Version.status == "active",
        )
    offices = list(await db.scalars(sites.order_by(Office.name)))
    positions = await db.execute(select(Position.id, Position.name).where(
        Position.organization_id == org_id, Position.deleted_at.is_(None)
    ).order_by(Position.name))
    items, seen = [], set()
    for row in await db.scalars(rows.order_by(Version.created_at.desc(), Version.version.desc())):
        key = (row.series_id, "legacy" if row.legacy else "draft" if row.status == "draft" else row.id)
        historical = key in seen or (row.status == "draft" and (row.series_id, "published") in seen)
        if row.status == "active" and not row.legacy:
            seen.add((row.series_id, "published"))
        seen.add(key)
        if not manager and (historical or state(row, today) != "active"):
            continue
        item = snapshot(row)
        if not manager:
            item.update(reason="", description=None, workflow=None)
        items.append(dict(item, state=state(row, today), historical=historical, last_day=end_date(row)))
    return dict(today=today, manage=manager, viewer_id=ctx.user.id, items=items, defaults=VersionRules().model_dump(),
                offices=[dict(id=o.id, name=o.name, timezone=o.timezone, status=o.status) for o in offices],
                positions=[dict(id=k, name=v) for k, v in positions])


async def _delete_notices(db, org_id, version_ids):
    if not version_ids:
        return
    await db.execute(delete(PolicyNotice).where(
        PolicyNotice.organization_id == org_id,
        or_(*(PolicyNotice.event.like(f"{version_id}:%") for version_id in version_ids)),
    ))


async def _has_operational_reference(db, org_id, version_ids):
    if await db.scalar(select(AttendanceSession.id).where(
        AttendanceSession.organization_id == org_id,
        AttendanceSession.policy_id.in_(version_ids),
    ).limit(1)):
        return True
    identifiers = [str(version_id) for version_id in version_ids]
    if await db.scalar(select(AttendanceRecord.id).where(
        AttendanceRecord.organization_id == org_id,
        AttendanceRecord.policy_snapshot.op("->>")("policy_id").in_(identifiers),
    ).limit(1)):
        return True
    return bool(await db.scalar(select(OfflineGrant.id).where(
        OfflineGrant.policy.op("->>")("policy_id").in_(identifiers),
    ).limit(1)))


async def discard(db, ctx, org_id, draft_id, request):
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    await lock_organization(db, org_id)
    row = await db.scalar(select(Version).where(
        Version.organization_id == org_id, Version.id == draft_id
    ).with_for_update())
    if not row:
        raise NotFoundError("Draf tidak ditemukan.")
    if row.legacy or row.status != "draft" or row.approval_status not in {"not_submitted", "rejected", "cancelled"}:
        raise ConflictError("Hanya draf yang belum berlaku dan tidak menunggu persetujuan yang dapat dihapus.")
    if await _has_operational_reference(db, org_id, [row.id]):
        raise ConflictError("Draf sudah dirujuk oleh data operasional.")
    entry = await log_audit(db, ctx, action="attendance_policy.draft_deleted", resource_type="attendance_policy",
                    resource_id=row.series_id, organization_id=org_id, before=snapshot(row), request=request)
    entry.metadata_json = {"roles": sorted(ctx.roles)}
    await _delete_notices(db, org_id, [row.id])
    await db.delete(row)


async def discard_series(db, ctx, org_id, series_id, reason, request):
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Alasan wajib diisi.")
    if len(reason) > 500:
        raise ValidationError("Alasan maksimal 500 karakter.")
    await lock_organization(db, org_id)
    rows = list(await db.scalars(select(Version).where(
        Version.organization_id == org_id, Version.series_id == series_id
    ).order_by(Version.version).with_for_update()))
    if not rows:
        raise NotFoundError("Kebijakan tidak ditemukan.")
    allowed_approvals = {"not_submitted", "rejected", "cancelled"}
    if any(
        row.legacy or row.status != "draft" or row.approval_status not in allowed_approvals
        for row in rows
    ):
        raise ConflictError(
            "Hanya seri yang seluruh versinya berupa draf belum berlaku yang dapat dihapus."
        )
    version_ids = [row.id for row in rows]
    if await _has_operational_reference(db, org_id, version_ids):
        raise ConflictError("Kebijakan sudah dirujuk oleh data operasional.")
    before = {
        "series_id": str(series_id), "code": rows[0].code,
        "versions": [snapshot(row) for row in rows],
    }
    entry = await log_audit(
        db, ctx, action="attendance_policy.deleted", resource_type="attendance_policy",
        resource_id=series_id, organization_id=org_id, before=before, request=request,
    )
    entry.metadata_json = {
        "roles": sorted(ctx.roles), "reason": reason,
        "series_id": str(series_id), "version_ids": [str(version_id) for version_id in version_ids],
    }
    await _delete_notices(db, org_id, version_ids)
    for row in rows:
        await db.delete(row)
    await db.flush()


async def impact(db, ctx, org_id, payload: PolicyDraft, recipients=None):
    ctx.assert_org_manage(org_id)
    site = await validate_scope(db, org_id, payload.office_id, payload.position_id)
    day, last = payload.effective_from, payload.effective_until or date.max
    scope = (payload.office_id, payload.position_id)
    wrong_scope = await db.scalar(select(Version.id).where(
        Version.organization_id == org_id, Version.code == payload.code.upper(),
        or_(Version.office_id.is_distinct_from(payload.office_id),
            Version.position_id.is_distinct_from(payload.position_id)),
    ).limit(1))
    if wrong_scope:
        raise ConflictError("Kode sudah dipakai pada cakupan lain.")
    groups = defaultdict(list)
    conflicts = []
    for row in await db.scalars(candidate_versions(org_id).where(
        Version.status == "active", Version.effective_from <= last,
        or_(Version.effective_until.is_(None), Version.effective_until >= day),
    )):
        key = row.office_id, row.position_id
        groups[key].append(row)
        if key == scope and (end_date(row) or date.max) >= day:
            conflicts.append(row.code)

    def applicable(office_id, position_id, on_date):
        keys = [(None, None)]
        if office_id:
            keys.append((office_id, None))
        if position_id:
            keys.append((office_id, position_id))
        return select_layers((row for key in keys for row in groups[key]), on_date)

    layers = applicable(*scope, day)
    before = merge_rules(layers, site)
    parent = [v for v in layers if (v.office_id, v.position_id) != scope]
    candidate = Version(code=payload.code.upper(), version=0, office_id=payload.office_id,
                        position_id=payload.position_id, legacy=False,
                        rules=payload.rules.model_dump(exclude_unset=bool(site)))
    after = merge_rules([*parent, candidate], site)
    old, new = before["rules"], after["rules"]
    risks = []
    if old.get("geofence_required", True) and not new.get("geofence_required", True):
        risks.append("Bebas lokasi")
    if new.get("geofence_radius_meters", 0) > old.get("geofence_radius_meters", 100):
        risks.append("Radius diperbesar")
    if any(old.get(k, True) and not new.get(k, True) for k in ("biometric_required", "liveness_required")):
        risks.append("Verifikasi wajah diturunkan")
    if new.get("allow_unscheduled_attendance") and not old.get("allow_unscheduled_attendance"):
        risks.append("Pengajuan kehadiran tanpa jadwal diaktifkan")
    if new.get("allow_offline_submission") and not old.get("allow_offline_submission"):
        risks.append("Absensi luring diaktifkan")

    locations = select(Office).where(
        Office.organization_id == org_id, Office.deleted_at.is_(None), Office.status == "active"
    )
    if site:
        locations = locations.where(Office.id == site.id)
    offices = {o.id: o for o in await db.scalars(locations.order_by(Office.name))}

    @lru_cache(maxsize=4096)
    def changed(office_id, position_id, on_date, shift_grace=None):
        current = applicable(office_id, position_id, on_date)
        proposed = [v for v in current if (v.office_id, v.position_id) != scope] + [candidate]
        proposed.sort(key=lambda v: (bool(v.office_id), bool(v.position_id)))
        values = merge_rules(current, offices[office_id])["rules"]
        updated = merge_rules(proposed, offices[office_id])["rules"]
        if updated.get("geofence_radius_meters", 100) > values.get("geofence_radius_meters", 100):
            if "Radius diperbesar" not in risks:
                risks.append("Radius diperbesar")
        if shift_grace is not None:
            values["grace_period_minutes"] = updated["grace_period_minutes"] = shift_grace
        return values != updated

    active = [Employee.organization_id == org_id, Employee.deleted_at.is_(None), Employee.status == "active"]
    if payload.position_id:
        active.append(Employee.position_id == payload.position_id)
    placed = select(Employee.id, Employee.position_id, EmployeeOffice.office_id).join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id).where(
        *active, EmployeeOffice.organization_id == org_id, EmployeeOffice.office_id.in_(offices.keys())
    )
    roster = select(
        Employee.id, Employee.position_id, RosterAssignment.office_id, RosterAssignment.duty_date,
        Shift.grace_period_minutes, Shift.inherit_grace,
    ).select_from(Employee).join(
        RosterAssignment, RosterAssignment.employee_id == Employee.id
    ).outerjoin(Shift, (Shift.id == RosterAssignment.shift_id) & (Shift.office_id == RosterAssignment.office_id) & (Shift.organization_id == org_id)).where(
        *active, RosterAssignment.organization_id == org_id, RosterAssignment.office_id.in_(offices.keys()),
        RosterAssignment.duty_date.between(day, last), RosterAssignment.status == "assigned",
        RosterAssignment.planned_start > datetime.now(timezone.utc),
    )
    people, affected, shifts = set(), set(), 0
    for person, job, office_id in await db.execute(placed):
        if changed(office_id, job, day):
            people.add(person)
            affected.add(office_id)
    for person, job, office_id, duty_date, grace, inherit in await db.execute(roster):
        if changed(office_id, job, duty_date, None if inherit else grace):
            shifts += 1
            people.add(person)
            affected.add(office_id)
    for office_id in offices:
        if changed(office_id, payload.position_id, day):
            affected.add(office_id)
    if recipients is not None:
        recipients.update(people)
    return dict(before=before, after=after, parent=merge_rules(parent, site),
                missing_base=bool(site and not any(not v.office_id for v in parent)), conflicts=conflicts, risks=risks,
                offices=[o.name for o in offices.values() if o.id in affected], employees=len(people), shifts=shifts)


def duties(ctx, org_id):
    manager = access(ctx, org_id)
    stmt = select(RosterAssignment, Employee, Office).join(
        Employee, Employee.id == RosterAssignment.employee_id
    ).join(Office, Office.id == RosterAssignment.office_id).where(
        RosterAssignment.organization_id == org_id, Employee.organization_id == org_id,
        Office.organization_id == org_id, Office.deleted_at.is_(None), Employee.deleted_at.is_(None),
        RosterAssignment.status.notin_(("cancelled", "replaced")),
    )
    if not manager:
        stmt = stmt.where(Office.id.in_(visible_offices(ctx)), Employee.manager_id == ctx.employee_id)
    return stmt


async def assignments(db, ctx, org_id, office_id, day):
    rows = await db.execute(duties(ctx, org_id).where(
        Office.id == office_id, RosterAssignment.duty_date == day
    ).order_by(Employee.full_name, RosterAssignment.planned_start))
    return [dict(id=d.id, employee_id=e.id, name=e.full_name, position_id=e.position_id,
                 start=d.planned_start.astimezone(local_zone(o.timezone)).strftime("%Y-%m-%dT%H:%M"),
                 end=d.planned_end.astimezone(local_zone(o.timezone)).strftime("%Y-%m-%dT%H:%M"))
            for d, e, o in rows]


async def simulate(db, ctx, org_id, payload: Simulation):
    row = (await db.execute(duties(ctx, org_id).where(RosterAssignment.id == payload.assignment_id))).first()
    if not row:
        raise NotFoundError("Penugasan tidak ditemukan.")
    duty, person, office = row
    if payload.draft_id:
        ctx.assert_org_manage(org_id)
    probe = PolicyPreview(office_id=office.id, position_id=person.position_id, on_date=duty.duty_date,
                          draft_ids=[payload.draft_id] if payload.draft_id else [])
    layers = await effective_layers(db, org_id, probe)
    if not layers:
        raise NotFoundError("Tidak ada kebijakan pada tanggal ini.")
    result = merge_rules(layers, office)
    rules = result["rules"]
    tz = local_zone(office.timezone)
    point = payload.local_time.replace(tzinfo=tz)
    start, end = duty.planned_start.astimezone(tz), duty.planned_end.astimezone(tz)
    earliest = start - timedelta(minutes=rules["allowed_early_checkin_minutes"])
    latest = start + timedelta(minutes=rules["allowed_late_checkin_minutes"])
    closing = end + timedelta(minutes=rules.get("allowed_late_checkout_minutes", 120))
    if duty.shift_id:
        shift = await db.scalar(select(Shift).where(Shift.id == duty.shift_id, Shift.organization_id == org_id, Shift.office_id == duty.office_id))
        if shift and (not shift.inherit_grace if any(not v.legacy for v in layers) else shift.grace_period_minutes > 0):
            rules["grace_period_minutes"] = shift.grace_period_minutes
            result["sources"]["grace_period_minutes"] = dict(scope="shift", code=shift.code)
    reasons = []
    rejected = False
    if rules["geofence_required"] and payload.distance > rules["geofence_radius_meters"]:
        reasons.append("Di luar radius")
        rejected = rules["outside_geofence_action"] == "reject"
    if any(not v.legacy for v in layers):
        if (not earliest <= point <= latest if payload.event_type == "check_in" else point > closing):
            reasons.append("Di luar waktu normal")
        if rules["require_hr_approval"] or rules["require_supervisor_approval"]:
            reasons.append("Persetujuan wajib")
    if payload.event_type == "check_out" and point < start:
        rejected = True
        reasons.append("Pulang sebelum awal penugasan")
    delay = int((point - start).total_seconds() // 60) if payload.event_type == "check_in" else 0
    if delay <= rules["grace_period_minutes"]:
        delay = 0
    elif all(v.legacy for v in layers):
        delay -= rules["grace_period_minutes"]
    return dict(**result, timezone=office.timezone, reasons=reasons, late=delay,
                verdict="Ditolak" if rejected else "Perlu tinjauan" if reasons else "Sesuai",
                windows=[d.strftime("%d/%m %H:%M") for d in (earliest, latest, closing)])
