"""Online-only SOS. Location age is explicit, including when using the most recent evidence."""
from datetime import timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from pydantic import AwareDatetime, Field
from sqlalchemy import select

from app.attendance.repositories import get_open_record
from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import require_enabled
from app.driver.scope import reviewers
from app.driver.trips import Form, Point, context, database, driver, placements
from app.models.entities import DriverAlert, DriverPermit, DriverTrip, Employee, PolicyNotice
from app.services.audit_service import log_audit
from app.backups.receipts import fingerprint

router = APIRouter()


class Alert(Form):
    id: UUID
    category: Literal["accident", "breakdown", "threat", "medical", "other"]
    note: str = Field(default="", max_length=500)
    at: AwareDatetime
    point: Point | None = None
    permit_id: UUID | None = None
    office_id: UUID | None = None


def show(item):
    result = dict(item.details, id=item.id, status=item.status, received_at=item.created_at)
    result.pop("_request_digest", None)
    return result


@router.post("/sos")
async def send(payload: Alert, ctx=context, db=database):
    person, org = await driver(db, ctx)
    await db.scalar(select(Employee.id).where(Employee.id == person.id).with_for_update())
    prior = await db.get(DriverAlert, payload.id)
    if prior:
        if prior.employee_id != person.id or prior.organization_id != org.id:
            raise ForbiddenError("SOS tidak tersedia.")
        if prior.details.get("_request_digest") != fingerprint("driver_sos", payload):
            raise ConflictError("Isi SOS berbeda atau transaksi lama perlu diperiksa.")
        return show(prior)
    now = utcnow()
    if not -10 <= (now-payload.at).total_seconds() <= 90:
        raise ValidationError("SOS memerlukan koneksi saat ini.")
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    record = await get_open_record(db, org.id, person.id, on_date=today)
    trip = await db.scalar(select(DriverTrip).where(DriverTrip.organization_id == org.id,
        DriverTrip.employee_id == person.id, DriverTrip.ended_at.is_(None)))
    permit = await db.scalar(select(DriverPermit).where(DriverPermit.organization_id == org.id,
        DriverPermit.employee_id == person.id, DriverPermit.state.in_(("driving", "waiting")),
        ).order_by(DriverPermit.issued_at.desc()).limit(1))
    if payload.permit_id and not trip:
        declared = await db.get(DriverPermit, payload.permit_id)
        if (declared and declared.employee_id == person.id and declared.organization_id == org.id
                and declared.state in ("issued", "driving", "waiting")):
            permit = declared
    location = None
    if trip or permit:
        active = trip or permit
        office = trip.office_id if trip else UUID(permit.terms["office"])
        plate = trip.route["plate"] if trip else permit.terms["route"]["plate"]
        if active.events:
            event = active.events[-1]
            location = {k: event[k] for k in ("latitude", "longitude", "captured_at")}
    else:
        active, plate = None, None
        offices, _ = await placements(db, org, person.id, today)
        office = record.office_id if record else payload.office_id if payload.office_id in offices else None
        if not office and len(offices) == 1:
            office = offices[0]
    if not office:
        raise ConflictError("Pilih lokasi penempatan untuk SOS.")
    if not location and record and record.latitude is not None:
        location = dict(latitude=record.latitude, longitude=record.longitude, captured_at=record.occurred_at.isoformat())
    if payload.point and payload.point.captured_at.tzinfo and not payload.point.mocked and abs(now-payload.point.captured_at) <= timedelta(seconds=120):
        location = payload.point.model_dump(mode="json")
    scope = await reviewers(db, ctx)
    recipients, route = scope.recipients(office, person.id)
    if not recipients:
        raise ConflictError("Belum ada penerima SOS. Hubungi bantuan secara langsung.")
    item = DriverAlert(id=payload.id, organization_id=org.id, employee_id=person.id, office_id=office,
        created_at=now, status="open", details=dict(driver=person.full_name, category=payload.category,
        _request_digest=fingerprint("driver_sos", payload),
        note=payload.note, plate=plate, trip_id=str(active.id) if active else None, location=location,
        triggered_at=payload.at.isoformat(), offline_trip=bool(permit and not trip)))
    db.add(item)
    for user in recipients:
        db.add(PolicyNotice(organization_id=org.id, user_id=user, event=f"driver-sos:{item.id}",
            message="SOS Driver. Segera buka Pengawasan Driver untuk melihat lokasi dan menindaklanjuti.",
            email_pending=False, push_pending=True))
    await log_audit(db, ctx, action="driver.sos_created", resource_type="driver_alert",
                    resource_id=item.id, after=dict(route=route))
    result = show(item)
    await db.commit()
    return result


@router.get("/sos")
async def mine(ctx=context, db=database):
    person, org = await driver(db, ctx)
    alerts = await db.scalars(select(DriverAlert).where(DriverAlert.organization_id == org.id,
        DriverAlert.employee_id == person.id).order_by(DriverAlert.created_at.desc()).limit(5))
    return [show(a) for a in alerts]


@router.post("/sos/{key}/{action}")
async def respond(key: UUID, action: Literal["acknowledge", "resolve"], ctx=context, db=database):
    await require_enabled(db, ctx.organization_id)
    item = await db.scalar(select(DriverAlert).where(DriverAlert.organization_id == ctx.organization_id,
                                                  DriverAlert.id == key).with_for_update())
    if not item:
        raise ForbiddenError("SOS tidak tersedia.")
    scope = await reviewers(db, ctx)
    scope.require(item.office_id, item.employee_id)
    if item.status != ("open" if action == "acknowledge" else "acknowledged"):
        raise ConflictError("Status SOS sudah berubah.")
    item.status = "acknowledged" if action == "acknowledge" else "resolved"
    item.history = [*item.history, dict(action=action, user=str(ctx.user.id), at=utcnow().isoformat())]
    owner = scope.owners.get(item.employee_id)
    if owner:
        db.add(PolicyNotice(organization_id=item.organization_id, user_id=owner,
            event=f"driver-sos:{key}:{action}", email_pending=False, push_pending=True,
            message="SOS Anda telah diterima pemeriksa." if action=="acknowledge" else "Penanganan SOS selesai."))
    await log_audit(db, ctx, action=f"driver.sos_{action}", resource_type="driver_alert", resource_id=key)
    result = show(item)
    await db.commit()
    return result


@router.get("/sos/context")
async def sos_context(ctx=context, db=database):
    from app.models.entities import Office
    person, org = await driver(db, ctx)
    offices, _ = await placements(db, org, person.id, utcnow().astimezone(ZoneInfo(org.timezone)).date())
    sites = await db.execute(select(Office.id, Office.name).where(Office.id.in_(offices),
                                  Office.organization_id == org.id).order_by(Office.name))
    return dict(offices=sites.mappings().all(), alerts=await mine(ctx, db))
