"""Explicit HR retention runs. Recheck age, ownership and pending work under lock on apply."""
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import String, cast, or_, select

from app.biometrics.services._common import utcnow
from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.driver.registry import RetentionKind, admin, check_version
from app.models.entities import (
    AttendanceCorrectionRequest, AttendanceRecord, DriverAlert, DriverCorrection, DriverDocumentArchive,
    DriverPermit, DriverTrip, DriverVehicle, Organization, ReportOvertimeRequest,
)
from app.services.audit_service import log_audit

router = APIRouter(prefix="/organizations/{organization_id}")


class RetentionRun(BaseModel, extra="forbid"):
    version: int = Field(ge=1)
    kind: RetentionKind
    preview: StrictBool = True
    ids: set[UUID] = Field(default_factory=set, max_length=100)


async def held(db, org_id):
    """Hold related evidence while a reviewer, dispatcher or payroll approver still needs it."""
    people, vehicles = set(), set()
    pending = select(DriverCorrection.trip_id).where(DriverCorrection.decision.is_(None))
    pending_ot = select(ReportOvertimeRequest.record_id).where(ReportOvertimeRequest.status == "pending")
    changes = select(AttendanceCorrectionRequest.attendance_record_id).where(
        AttendanceCorrectionRequest.organization_id == org_id, AttendanceCorrectionRequest.approval_status == "pending")
    unresolved = (cast(DriverTrip.flags, String) != "[]") & (
        DriverTrip.review["exception"].as_string().is_(None))
    rows = await db.execute(select(DriverTrip.employee_id, DriverTrip.vehicle_id)
        .join(AttendanceRecord, AttendanceRecord.id == DriverTrip.attendance_id)
        .where(DriverTrip.organization_id == org_id, AttendanceRecord.organization_id == org_id,
               or_(DriverTrip.ended_at.is_(None), unresolved, DriverTrip.id.in_(pending),
                   DriverTrip.attendance_id.in_(pending_ot), DriverTrip.attendance_id.in_(changes),
                   AttendanceRecord.approval_status == "pending")).distinct())
    for employee, vehicle in rows:
        people.add(employee)
        vehicles.add(vehicle)
    open_alerts = await db.execute(select(DriverAlert.employee_id, DriverAlert.details["plate"].as_string())
        .where(DriverAlert.organization_id == org_id, DriverAlert.status != "resolved"))
    plates = set()
    for employee, plate in open_alerts:
        people.add(employee)
        if plate:
            plates.add(plate)
    if plates:
        vehicles.update(await db.scalars(select(DriverVehicle.id).where(
            DriverVehicle.organization_id == org_id, DriverVehicle.plate.in_(plates))))
    for employee, terms in await db.execute(select(DriverPermit.employee_id, DriverPermit.terms).where(
            DriverPermit.organization_id == org_id, DriverPermit.state.in_(("driving", "waiting")))):
        people.add(employee)
        vehicles.add(UUID(terms["plan"]["vehicle_id"]))
    return people, vehicles


def candidates(org_id, kind, cutoff):
    if kind in {"license", "vehicle"}:
        return DriverDocumentArchive, select(DriverDocumentArchive).where(
            DriverDocumentArchive.organization_id == org_id, DriverDocumentArchive.kind == kind,
            DriverDocumentArchive.archived_at <= cutoff)
    if kind == "emergency":
        return DriverAlert, select(DriverAlert).where(
            DriverAlert.organization_id == org_id, DriverAlert.status == "resolved",
            DriverAlert.created_at <= cutoff)
    if kind == "correction":
        return DriverCorrection, select(DriverCorrection, DriverTrip).join(
            DriverTrip, DriverTrip.id == DriverCorrection.trip_id).where(
            DriverTrip.organization_id == org_id, DriverCorrection.submitted_at <= cutoff,
            DriverCorrection.decision.is_not(None), DriverCorrection.proof.is_not(None))
    stmt = select(DriverTrip).where(DriverTrip.organization_id == org_id, DriverTrip.ended_at <= cutoff)
    if kind == "odometer":
        return DriverTrip, stmt.where(or_(DriverTrip.start_photo.is_not(None), DriverTrip.end_photo.is_not(None)))
    # Never cascade across a longer retention period or a replacement journey.
    return DriverTrip, stmt.where(
        DriverTrip.start_photo.is_(None), DriverTrip.end_photo.is_(None),
        DriverTrip.id.not_in(select(DriverCorrection.trip_id).where(DriverCorrection.proof.is_not(None))),
        DriverTrip.id.not_in(select(DriverTrip.previous_id).where(DriverTrip.previous_id.is_not(None))))


async def expire(db, kind, item):
    if kind == "odometer":
        item.start_photo = item.end_photo = None
    elif kind == "correction":
        item.proof = None
    else:
        if kind == "trip":
            for change in await db.scalars(select(DriverCorrection).where(DriverCorrection.trip_id == item.id)):
                await db.delete(change)
            permit = await db.get(DriverPermit, item.id, with_for_update=True)
            if permit and permit.organization_id == item.organization_id and permit.state == "submitted":
                # Preserve the digests and terminal state for idempotent signed retries.
                permit.events, permit.terms = [], {"office": str(item.office_id)}
            await db.flush()
        await db.delete(item)


@router.post("/retention")
async def retention(organization_id: UUID, payload: RetentionRun, request: Request,
                    ctx=Depends(admin), db=Depends(get_db)):
    org = await db.get(Organization, organization_id, with_for_update=True, populate_existing=True)
    settings = org.driver_settings or {}
    check_version(payload.version, settings.get("version", 0))
    kind = payload.kind
    days = settings.get("retention_days", {}).get(kind)
    if not days or not payload.preview and not payload.ids:
        raise ConflictError("Atur masa simpan dan pilih bukti sebelum menghapus.")
    cutoff = utcnow() - timedelta(days=days)
    model, stmt = candidates(org.id, kind, cutoff)
    if payload.ids:
        stmt = stmt.where(model.id.in_(payload.ids))
    if not payload.preview:
        stmt = stmt.with_for_update()
    rows = await db.execute(stmt.order_by(model.id))
    people, vehicles = await held(db, org.id)
    selected = []
    for row in rows:
        item = row[0]
        if kind in {"license", "vehicle"}:
            if item.subject_id in (vehicles if kind == "vehicle" else people):
                continue
        else:
            trip = row[-1]
            if trip.employee_id in people or getattr(trip, "vehicle_id", None) in vehicles:
                continue
            if kind == "emergency" and (not item.history or datetime.fromisoformat(item.history[-1]["at"]) > cutoff):
                continue
            if kind == "correction" and datetime.fromisoformat(item.decision["at"]) > cutoff:
                continue
        selected.append(item)
        if len(selected) == 100:
            break
    ids = [item.id for item in selected]
    if not payload.preview:
        if set(ids) != payload.ids:
            raise ConflictError("Bukti belum kedaluwarsa atau masih dalam pemeriksaan.")
        for item in selected:
            await expire(db, kind, item)
        await log_audit(db, ctx, organization_id=org.id, action="driver.retention_applied",
                        resource_type="organization", resource_id=org.id, request=request,
                        after=dict(kind=kind, days=days, ids=list(map(str, ids))))
        await db.commit()
    return dict(preview=payload.preview, kind=kind, ids=ids)
