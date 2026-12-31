"""Append-only correction requests. The original readings and evidence are never overwritten."""
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy import select

from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import require_enabled
from app.driver.registry import seal, unseal
from app.driver.scope import reviewers
from app.driver.trips import Form, context, database, driver
from app.models.entities import AttendanceRecord, DriverCorrection, DriverTrip, DriverVehicle, PolicyNotice
from app.phase6.periods import require_open
from app.services.audit_service import log_audit

router = APIRouter()


class Correction(Form):
    reason: str = Field(min_length=1, max_length=500)
    photo: str = Field(min_length=1, max_length=6000000)
    end_km: int | None = Field(default=None, strict=True, ge=0, le=99999999)
    destination: str | None = Field(default=None, min_length=1, max_length=250)
    purpose: str | None = Field(default=None, min_length=1, max_length=250)


class Decision(Form):
    action: Literal["approve", "reject"]
    note: str = Field(min_length=1, max_length=500)
    correction_id: UUID | None = None


async def locked(db, ctx, key):
    await require_enabled(db, ctx.organization_id)
    trip = await db.scalar(select(DriverTrip).where(DriverTrip.id == key,
        DriverTrip.organization_id == ctx.organization_id).with_for_update())
    if not trip:
        raise ForbiddenError("Perjalanan tidak tersedia.")
    return trip


async def pending(db, key):
    return await db.scalar(select(DriverCorrection).where(DriverCorrection.trip_id == key,
                                                          DriverCorrection.decision.is_(None)))


async def period(db, trip):
    record = await db.get(AttendanceRecord, trip.attendance_id)
    await require_open(db, record.office_id, record.attendance_date)


def values(trip):
    return dict(end_km=trip.end_km, destination=trip.route["destination"], purpose=trip.route["purpose"]) | (
        trip.review or {}).get("effective", {})


@router.post("/trips/{key}/corrections", status_code=201)
async def correct(key: UUID, payload: Correction, request: Request, ctx=context, db=database):
    person, org = await driver(db, ctx)
    trip = await locked(db, ctx, key)
    if trip.employee_id != person.id:
        raise ForbiddenError("Hanya pemilik perjalanan dapat mengajukan koreksi.")
    if not trip.ended_at or await pending(db, key):
        raise ConflictError("Selesaikan perjalanan dan pengajuan sebelumnya.")
    changes = payload.model_dump(exclude_none=True, exclude={"photo", "reason"})
    if not any(values(trip)[k] != v for k, v in changes.items()) or changes.get("end_km", trip.start_km) < trip.start_km:
        raise ValidationError("Periksa nilai koreksi dan odometer awal.")
    await period(db, trip)
    item_id = uuid4()
    db.add(DriverCorrection(id=item_id, trip_id=key, submitted_by=ctx.user.id, reason=payload.reason,
        proposed=changes, proof=seal(payload.photo, f"correction:{org.id}:{item_id}")))
    scope = await reviewers(db, ctx)
    recipients, route = scope.recipients(trip.office_id, person.id)
    for user in recipients:
        db.add(PolicyNotice(organization_id=org.id, user_id=user, event=f"driver-correction:{item_id}",
            message="Koreksi perjalanan Driver menunggu pemeriksaan.", email_pending=False, push_pending=True))
    await log_audit(db, ctx, action="driver.correction_requested", resource_type="driver_trip",
                    resource_id=key, after=dict(route=route, correction_id=str(item_id)), request=request)
    await db.commit()
    return dict(id=item_id, status="pending")


@router.get("/trips/{key}/corrections")
async def history(key: UUID, ctx=context, db=database):
    trip = await locked(db, ctx, key)
    if trip.employee_id == ctx.employee_id:
        await driver(db, ctx)
    else:
        (await reviewers(db, ctx)).require(trip.office_id, trip.employee_id)
    items = await db.scalars(select(DriverCorrection).where(DriverCorrection.trip_id == key)
                              .order_by(DriverCorrection.submitted_at))
    return [dict(id=c.id, reason=c.reason, proposed=c.proposed, submitted_at=c.submitted_at,
                 decision=c.decision) for c in items]


@router.get("/corrections/{key}/proof")
async def proof(key: UUID, ctx=context, db=database):
    await require_enabled(db, ctx.organization_id)
    row = (await db.execute(select(DriverTrip, DriverCorrection).join(DriverCorrection,
        DriverCorrection.trip_id == DriverTrip.id).where(DriverCorrection.id == key,
        DriverTrip.organization_id == ctx.organization_id))).first()
    if not row:
        raise ForbiddenError("Bukti tidak tersedia.")
    trip, item = row
    if trip.employee_id == ctx.employee_id:
        await driver(db, ctx)
    else:
        (await reviewers(db, ctx)).require(trip.office_id, trip.employee_id)
    await db.refresh(item, ["proof"])
    if not item.proof:
        raise ConflictError("Masa simpan bukti telah berakhir.")
    photo = unseal(item.proof, f"correction:{ctx.organization_id}:{key}")["photo"]
    return JSONResponse({"photo": photo}, headers={"Cache-Control": "private, no-store"})


@router.post("/trips/{key}/review")
async def review(key: UUID, payload: Decision, request: Request, ctx=context, db=database):
    trip = await locked(db, ctx, key)
    scope = await reviewers(db, ctx)
    route = scope.require(trip.office_id, trip.employee_id)
    item = await pending(db, key)
    if (not trip.ended_at or (item.id if item else None) != payload.correction_id
            or not item and (not trip.flags or (trip.review or {}).get("exception"))):
        raise ConflictError("Perjalanan aktif atau antrean telah berubah.")
    if trip.employee_id == ctx.employee_id or item and item.submitted_by == ctx.user.id:
        raise ForbiddenError("Pengajuan sendiri tidak dapat diputuskan.")
    await period(db, trip)
    decision = dict(action=payload.action, note=payload.note, by=str(ctx.user.id), at=utcnow().isoformat(), route=route)
    state = dict(trip.review or {})
    if item:
        item.decision = dict(decision, before=values(trip))
        if payload.action == "approve":
            state["effective"] = values(trip) | item.proposed
            if "end_km" in item.proposed:
                vehicle = await db.get(DriverVehicle, trip.vehicle_id, with_for_update=True)
                newer = await db.scalar(select(DriverTrip.id).where(DriverTrip.vehicle_id == vehicle.id,
                    DriverTrip.started_at > trip.started_at).limit(1))
                if not newer and vehicle.odometer == values(trip)["end_km"]:
                    vehicle.odometer = item.proposed["end_km"]
                    vehicle.version += 1
        state["last_correction"] = decision
    else:
        state["exception"] = decision
        if payload.action == "approve" and "offline" in trip.flags and values(trip)["end_km"] is not None:
            vehicle = await db.get(DriverVehicle, trip.vehicle_id, with_for_update=True)
            newer = await db.scalar(select(DriverTrip.id).where(DriverTrip.vehicle_id == vehicle.id,
                DriverTrip.started_at > trip.started_at).limit(1))
            if not newer and vehicle.odometer == trip.events[0].get("previous_km"):
                vehicle.odometer = values(trip)["end_km"]
                vehicle.version += 1
    trip.review = state
    owner = scope.owners.get(trip.employee_id)
    if owner:
        db.add(PolicyNotice(organization_id=ctx.organization_id, user_id=owner,
            event=f"driver-result:{item.id if item else key}", message="Hasil pemeriksaan perjalanan tersedia.",
            email_pending=False, push_pending=True))
    await log_audit(db, ctx, action="driver.correction_decided" if item else "driver.trip_reviewed",
        resource_type="driver_trip", resource_id=key, request=request,
        after=dict(route=route, action=payload.action, correction_id=str(item.id) if item else None))
    await db.commit()
    return decision
