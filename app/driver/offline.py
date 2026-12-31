"""A device-bound permit covers one journey. Accept signed events in order, including retries."""
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, Field, ValidationError as InvalidBody
from sqlalchemy import or_, select

from app.attendance.repositories import get_open_record
from app.attendance.services.offline_grants import verify_signature
from app.biometrics.services._common import utcnow
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import scoped_settings, require_enabled
from app.driver.registry import Rules, eligibility, seal
from app.driver.reminders import notify_trip, warn_expired_license
from app.driver.scope import reviewers
from app.phase6.periods import require_open
from app.driver.trips import (
    Evidence, Finish, Form, Route, Step, context, database, driver, locked_order, placements, reserve, validate_plan, validate_vehicle,
)
from app.driver.workday import require_closed_break
from app.models.entities import (
    AttendanceBreak, AttendanceRecord, DriverLicense, DriverOrder, DriverPermit, DriverTrip, DriverVehicle,
    InstallationKey, PersonalBinding,
)
from app.services.audit_service import log_audit

router = APIRouter()


class Plan(Form):
    vehicle_id: UUID
    contract_id: UUID | None = None
    order_id: UUID | None = None
    route: Route | None = None


class Departure(Evidence):
    km: int = Field(strict=True, ge=0, le=99999999)


class Capture(Form):
    sequence: int = Field(strict=True, ge=0)
    at: AwareDatetime
    action: Literal["start", "wait", "resume", "stop", "complete", "interrupt"]
    body: dict


class Signed(Form):
    signed_capture: str = Field(min_length=1, max_length=6700000)
    signature: str = Field(min_length=1, max_length=256)


async def device(db, request, person):
    audience, _, binding_id = request.state.session_scope
    if audience != "mobile" or not binding_id:
        raise ForbiddenError("Izin luring memerlukan perangkat pribadi terdaftar.")
    key = await db.scalar(select(InstallationKey.public_key).join(PersonalBinding,
        PersonalBinding.key_id == InstallationKey.id).where(
        PersonalBinding.id == binding_id, PersonalBinding.employee_id == person.id,
        PersonalBinding.organization_id == person.organization_id, PersonalBinding.user_id == person.user_id,
        PersonalBinding.state == "active", InstallationKey.purpose == "personal",
        InstallationKey.organization_id == person.organization_id).with_for_update(of=PersonalBinding))
    if not key:
        raise ForbiddenError("Perangkat tidak aktif.")
    return binding_id, key


def receipt(permit):
    return dict(id=permit.id, issued_at=permit.issued_at, expires_at=permit.expires_at,
                route=permit.terms["route"], km=permit.terms["km"], minutes=permit.terms["minutes"])


@router.post("/offline/permits")
async def prepare(payload: Plan, request: Request, ctx=context, db=database):
    person, org = await driver(db, ctx)
    binding, _ = await device(db, request, person)
    now = utcnow()
    zone = ZoneInfo(org.timezone)
    today = now.astimezone(zone).date()
    row = await get_open_record(db, org.id, person.id, on_date=today, for_update=True)
    if (not row or row.service_line_at_entry != "driver" or row.check_in_status != "accepted"
            or row.check_out_status == "pending_review"
            or not (row.policy_snapshot or {}).get("allow_offline_submission")):
        raise ForbiddenError("Periode kerja tidak mengizinkan perjalanan luring.")
    minutes = min(1440, get_settings().attendance_offline_window_minutes,
                  row.policy_snapshot.get("offline_window_minutes", 0))
    if minutes <= 0:
        raise ForbiddenError("Izin luring tidak tersedia.")
    await require_closed_break(db, row)
    existing = await db.scalar(select(DriverPermit).where(DriverPermit.attendance_id == row.id,
        DriverPermit.binding_id == binding, DriverPermit.state == "issued").with_for_update())
    if existing:
        if existing.expires_at > now:
            if existing.terms["plan"] == payload.model_dump(mode="json"):
                return receipt(existing)
            raise ConflictError("Batalkan izin sebelumnya sebelum mengganti perjalanan.")
        existing.state = "expired"
        await db.flush()
    office_id, contract_id = row.office_id, payload.contract_id
    if payload.order_id:
        order = await locked_order(db, ctx, payload.order_id, person.id)
        if order.status != "accepted":
            raise ConflictError("Terima order terlebih dahulu.")
        office_id, contract_id, route = order.office_id, order.contract_id, order.route
    elif payload.route:
        route = payload.route.model_dump()
    else:
        raise ConflictError("Order atau rencana perjalanan diperlukan.")
    offices, contracts = await placements(db, org, person.id, today)
    validate_plan(row, contracts, contract_id, route, payload.order_id)
    client_id = None
    if contract_id:
        if contract_id not in contracts:
            raise ForbiddenError("Penempatan tidak aktif.")
        contract, _ = contracts[contract_id]
        office_id, client_id = contract.office_id, contract.client_company_id
    if office_id not in offices and office_id != row.office_id:
        raise ForbiddenError("Penempatan tidak tersedia.")
    rules = Rules.model_validate(scoped_settings(org.driver_settings, office_id, person.position_id))
    if not rules.offline or (not payload.order_id and not rules.spontaneous):
        raise ForbiddenError("Kebijakan penempatan tidak mengizinkan perjalanan ini.")
    vehicle = await reserve(db, org.id, payload.vehicle_id)
    validate_vehicle(vehicle, row, office_id, client_id)
    license_row = await db.get(DriverLicense, person.id)
    error = eligibility(license_row, vehicle, rules, today, row.id)
    if error or license_row.organization_id != org.id:
        raise ConflictError(error or "SIM tidak tersedia.")
    expires = min(now + timedelta(minutes=minutes),
                  datetime.combine(license_row.expires_on + timedelta(days=1), datetime.min.time(), zone))
    terms = dict(minutes=minutes, plan=payload.model_dump(mode="json"), office=str(office_id),
                 contract=str(contract_id) if contract_id else None, km=vehicle.odometer,
                 vehicle_version=vehicle.version, policy_version=rules.version,
                 route=dict(route, plate=vehicle.plate, trip_minutes=rules.trip_minutes,
                            max_distance_km=rules.max_distance_km, signature_required=client_id in rules.signature_clients))
    permit = DriverPermit(organization_id=org.id, employee_id=person.id, binding_id=binding, attendance_id=row.id,
                          issued_at=now, expires_at=expires, terms=terms)
    db.add(permit)
    await db.flush()
    result = receipt(permit)
    await log_audit(db, ctx, action="driver.permit_issued", resource_type="driver_permit", resource_id=permit.id)
    await db.commit()
    return result


async def owned(db, ctx, request, key):
    person, org = await driver(db, ctx)
    binding, public_key = await device(db, request, person)
    permit = await db.scalar(select(DriverPermit).where(DriverPermit.id == key,
        DriverPermit.organization_id == org.id, DriverPermit.employee_id == person.id,
        DriverPermit.binding_id == binding).with_for_update())
    if not permit:
        raise ForbiddenError("Izin luring tidak sah.")
    return permit, public_key, org


@router.post("/offline/{key}/cancel")
async def cancel(key: UUID, request: Request, ctx=context, db=database):
    permit, _, _ = await owned(db, ctx, request, key)
    if permit.state not in ("issued", "cancelled", "expired"):
        raise ConflictError("Izin sudah digunakan.")
    permit.state = "cancelled"
    await db.commit()
    return dict(status="cancelled")


class Recovery(Form):
    reason: str = Field(min_length=5, max_length=500)
    ended_at: AwareDatetime


@router.post("/offline/{key}/recover")
async def recover(key: UUID, payload: Recovery, request: Request, ctx=context, db=database):
    org = await require_enabled(db, ctx.organization_id)
    permit = await db.scalar(select(DriverPermit).where(
        DriverPermit.id == key, DriverPermit.organization_id == org.id).with_for_update())
    if not permit or permit.employee_id == ctx.employee_id:
        raise ForbiddenError("Izin tidak tersedia.")
    scope = await reviewers(db, ctx)
    route = scope.require(UUID(permit.terms["office"]), permit.employee_id)
    if permit.state == "submitted" and permit.events:
        last = permit.events[-1]
        if (last.get("action") == "interrupt" and last.get("recorded_by") == str(ctx.user.id)
                and last.get("reason") == payload.reason
                and datetime.fromisoformat(last["at"]) == payload.ended_at):
            return dict(id=key, status="interrupted", review_required=True)
    if permit.state not in {"driving", "waiting"}:
        raise ConflictError("Tidak ada perjalanan luring aktif.")
    row = await db.get(AttendanceRecord, permit.attendance_id, with_for_update=True)
    if not row or row.organization_id != org.id or row.employee_id != permit.employee_id:
        raise ForbiddenError("Periode kerja tidak tersedia.")
    await require_open(db, row.office_id, row.attendance_date)
    now = utcnow()
    if not datetime.fromisoformat(permit.events[-1]["at"]) <= payload.ended_at <= now:
        raise ValidationError("Periksa waktu akhir perjalanan.")
    # Keep the signed events and digests intact. The manual event has no device evidence.
    event = dict(action="interrupt", at=payload.ended_at.isoformat(), reason=payload.reason,
                 recorded_by=str(ctx.user.id), recorded_at=now.isoformat())
    permit.events = [*permit.events, event]
    await materialize(db, permit, row, org, None, payload.ended_at, "interrupt")
    await log_audit(db, ctx, action="driver.permit_recovered", resource_type="driver_permit",
                    resource_id=key, request=request, after=dict(event, route=route))
    await db.commit()
    return dict(id=key, status="interrupted", review_required=True)


async def materialize(db, permit, row, org, payload, end, action):
    terms = permit.terms
    start = permit.events[0]
    begin = datetime.fromisoformat(start["at"])
    route = terms["route"]
    km = payload.km if payload else None
    interrupted = action == "interrupt"
    if interrupted and payload and not payload.reason:
        raise ValidationError("Alasan terhenti wajib diisi.")
    if not interrupted and (km is None or permit.state == "waiting"):
        raise ConflictError("Lanjutkan perjalanan dan isi odometer akhir.")
    if km is not None and km < start["km"]:
        raise ValidationError("Odometer akhir di bawah angka awal.")
    flags = ["offline"] if payload else ["offline", "manual_recovery"]
    if interrupted:
        flags.append("interrupted")
    if end-begin > timedelta(minutes=route["trip_minutes"]):
        flags.append("duration")
    if km is not None and km-start["km"] > route["max_distance_km"]:
        flags.append("distance")
    if terms["km"] is not None and start["km"] != terms["km"]:
        flags.append("odometer")
    if row.actual_check_out and end > row.actual_check_out or row.attendance_status == "rejected":
        flags.append("attendance_conflict")
    if await db.scalar(select(AttendanceBreak.id).where(AttendanceBreak.attendance_record_id == row.id,
        AttendanceBreak.started_at < end, or_(AttendanceBreak.ended_at.is_(None), AttendanceBreak.ended_at > begin))):
        flags.append("break_conflict")
    order_id = terms["plan"]["order_id"]
    if order_id:
        order = await db.get(DriverOrder, UUID(order_id), with_for_update=True)
        if order and order.employee_id == permit.employee_id and order.organization_id == org.id and order.status == "accepted":
            order.status = "started"
        else:
            order_id = None
            flags.append("order_conflict")
    vehicle = await db.get(DriverVehicle, UUID(terms["plan"]["vehicle_id"]), with_for_update=True)
    if not vehicle or vehicle.organization_id != org.id:
        raise ForbiddenError("Kendaraan tidak tersedia.")
    overlaps = list(await db.scalars(select(DriverTrip).where(DriverTrip.organization_id == org.id,
        or_(DriverTrip.vehicle_id == vehicle.id, DriverTrip.employee_id == permit.employee_id),
        DriverTrip.started_at < end, or_(DriverTrip.ended_at.is_(None), DriverTrip.ended_at > begin))
        .order_by(DriverTrip.id).with_for_update()))
    for other in overlaps:
        flag = "vehicle_conflict" if other.vehicle_id == vehicle.id else "driver_conflict"
        if flag not in flags:
            flags.append(flag)
        other.flags = sorted(set(other.flags + [flag]))
        review = dict(other.review or {})
        if review.get("exception"):
            review["prior_reviews"] = [*review.get("prior_reviews", []), review.pop("exception")]
            other.review = review
        await notify_trip(db, other, f"conflict:{permit.id}", "Bukti perjalanan bertumpang tindih. Periksa antrean.")
    temporary = vehicle.status == "temporary" and vehicle.details.get("approved_for") == str(row.id)
    if vehicle.version != terms["vehicle_version"] or (vehicle.status != "active" and not temporary):
        flags.append("vehicle_changed")
    if (org.driver_settings or {}).get("version", 0) != terms["policy_version"]:
        flags.append("policy_changed")
    await db.refresh(permit, ["start_photo"])
    trip = DriverTrip(id=permit.id, organization_id=org.id, employee_id=permit.employee_id,
        attendance_id=row.id, office_id=UUID(terms["office"]), vehicle_id=vehicle.id,
        contract_id=UUID(terms["contract"]) if terms["contract"] else None, order_id=UUID(order_id) if order_id else None,
        status="interrupted" if interrupted else "completed", route=route, flags=flags, events=permit.events,
        started_at=begin, ended_at=end, start_km=start["km"], end_km=km, start_photo=permit.start_photo,
        end_photo=seal(payload.photo, f"end:{org.id}:{permit.id}") if payload else None)
    if route["signature_required"] and not interrupted:
        if not payload.signature:
            raise ValidationError("Tanda tangan penumpang wajib diisi.")
        trip.signature = seal(payload.signature, f"signature:{org.id}:{permit.id}")
    db.add(trip)
    permit.start_photo = None
    permit.state = "submitted"
    await warn_expired_license(db, trip, org, end)
    await notify_trip(db, trip, "offline", "Perjalanan luring menunggu pemeriksaan.")
    await notify_trip(db, trip, "offline", "Bukti perjalanan diterima dan menunggu pemeriksaan.", to_driver=True)


@router.post("/offline/{key}/sync")
async def sync(key: UUID, payload: Signed, request: Request, ctx=context, db=database):
    permit, public_key, org = await owned(db, ctx, request, key)
    digest = sha256(payload.signed_capture.encode()).hexdigest()
    if verify_signature(public_key, permit.id, digest, payload.signature):
        await log_audit(db, ctx, action="driver.invalid_signature", resource_type="driver_permit", resource_id=key)
        await db.commit()
        raise ForbiddenError("Tanda tangan perangkat tidak sah.")
    try:
        capture = Capture.model_validate_json(payload.signed_capture)
        action = capture.action
        schema = Departure if action == "start" else Finish if action in ("complete", "interrupt") else Step
        body = schema.model_validate(capture.body)
    except InvalidBody:
        raise ValidationError("Bukti perjalanan tidak lengkap.") from None
    if capture.sequence < len(permit.digests) and permit.digests[capture.sequence] == digest:
        return dict(status="duplicate", sequence=capture.sequence)
    if capture.sequence != len(permit.digests) or permit.state in ("submitted", "cancelled"):
        raise ConflictError("Urutan atau isi bukti telah berubah.")
    now = utcnow()
    window = timedelta(minutes=min(1440, permit.terms["minutes"], get_settings().attendance_offline_window_minutes))
    if (capture.at > now+timedelta(seconds=10) or now-capture.at > window or capture.at < permit.issued_at
            or permit.events and capture.at < datetime.fromisoformat(permit.events[-1]["at"])):
        raise ConflictError("Waktu bukti di luar batas sinkronisasi.")
    row = await db.get(AttendanceRecord, permit.attendance_id, with_for_update=True)
    if row.organization_id != org.id or row.employee_id != permit.employee_id:
        raise ForbiddenError("Periode kerja tidak tersedia.")
    event = body.point.event(action, capture.at)
    if action == "start":
        if permit.state not in ("issued", "expired") or capture.at >= permit.expires_at:
            raise ConflictError("Izin mulai perjalanan tidak berlaku.")
        terms = permit.terms
        if (row.policy_snapshot or {}).get("driver_client") or terms.get("contract"):
            _, allowed = await placements(db, org, permit.employee_id, row.attendance_date)
            contract = UUID(terms["contract"]) if terms.get("contract") else None
            validate_plan(row, allowed, contract, terms["route"], terms["plan"].get("order_id"))
            vehicle = await db.get(DriverVehicle, UUID(terms["plan"]["vehicle_id"]), with_for_update=True)
            if not vehicle or vehicle.organization_id != org.id:
                raise ForbiddenError("Kendaraan tidak tersedia.")
            validate_vehicle(vehicle, row, allowed[contract][0].office_id, allowed[contract][0].client_company_id)
        if row.actual_check_out and capture.at > row.actual_check_out:
            raise ConflictError("Perjalanan dimulai setelah absen pulang.")
        km = permit.terms["km"]
        if km is not None and km != body.km and not body.reason:
            raise ValidationError("Jelaskan selisih odometer.")
        event.update(km=body.km, reason=body.reason, previous_km=km)
        permit.start_photo = seal(body.photo, f"start:{org.id}:{key}")
        permit.state = "driving"
    else:
        if permit.state not in ("driving", "waiting") or body.action != action:
            raise ConflictError("Perjalanan belum dimulai.")
        if isinstance(body, Step):
            if (permit.state == "waiting") != (action == "resume") or action == "stop" and not body.label:
                raise ConflictError("Periksa status perjalanan dan titik singgah.")
            event.update(label=body.label)
            permit.state = "waiting" if action == "wait" else "driving"
        else:
            event.update(reason=body.reason)
    permit.events = [*permit.events, event]
    permit.digests = [*permit.digests, digest]
    if isinstance(body, Finish):
        await materialize(db, permit, row, org, body, capture.at, action)
    result = dict(status=permit.state, sequence=capture.sequence)
    await db.commit()
    return result
