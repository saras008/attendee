"""Online Driver journeys. Serialize changes on the attendance and vehicle rows."""
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.attendance.repositories import get_open_record
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import require_enabled, scoped_settings
from app.driver.registry import Rules, seal, eligibility, unseal
from app.driver.reminders import notify_trip, warn_expired_license
from app.driver.placements import placements
from app.driver.scope import reviewers
from app.driver.workday import require_closed_break
from app.models.entities import (
    DriverLicense, DriverOrder, DriverTrip, DriverVehicle, Employee, PolicyNotice,
)
from app.permissions.dependencies import get_tenant_context

router = APIRouter()
context = Depends(get_tenant_context)
database = Depends(get_db)


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Route(Form):
    destination: str = Field(min_length=1, max_length=250)
    purpose: str = Field(min_length=1, max_length=250)
    instructed_by: str = Field(default="", max_length=120)
    passenger: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=500)
    estimate_minutes: int | None = Field(default=None, gt=0, le=10080)


class Assignment(Form):
    employee_id: UUID


class Order(Assignment):
    office_id: UUID
    contract_id: UUID | None = None
    route: Route


class Decision(Form):
    choice: Literal["accept", "reject"]
    reason: str = Field(default="", max_length=500)


class Point(Form):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float = Field(gt=0, le=100)
    mocked: StrictBool
    captured_at: datetime

    def event(self, action, now, **extra):
        if self.mocked or not self.captured_at.tzinfo or not -10 <= (now-self.captured_at).total_seconds() <= 120:
            raise ValidationError("Ambil GPS terbaru dari perangkat.")
        return dict(self.model_dump(mode="json"), action=action, at=now.isoformat(), **extra)


class Evidence(Form):
    point: Point
    source: Literal["camera"]
    photo: str = Field(min_length=1, max_length=6000000)
    reason: str = Field(default="", max_length=500)


class Start(Evidence):
    vehicle_id: UUID
    km: int = Field(strict=True, ge=0, le=99999999)
    order_id: UUID | None = None
    previous_id: UUID | None = None
    contract_id: UUID | None = None
    route: Route | None = None


class Finish(Evidence):
    km: int | None = Field(default=None, strict=True, ge=0, le=99999999)
    action: Literal["complete", "interrupt"]
    signature: str | None = Field(default=None, max_length=500000)


class Step(Form):
    action: Literal["wait", "resume", "stop"]
    point: Point
    label: str = Field(default="", max_length=180)


async def driver(db, ctx):
    person = await require_self_employee(db, ctx)
    if (ctx.is_client_viewer or person.organization_id != ctx.organization_id
            or person.user_id != ctx.user.id or person.service_line != "driver"):
        raise ForbiddenError("Akses khusus Driver.")
    return person, await require_enabled(db, ctx.organization_id)


@router.get("/orders")
async def orders(office_id: UUID, ctx=context, db=database):
    scope = await reviewers(db, ctx)
    org = await require_enabled(db, ctx.organization_id)
    if not any(scope.allows(office_id, person) for person in scope.owners):
        raise ForbiddenError("Lokasi di luar cakupan supervisor.")
    rows = await db.scalars(select(DriverOrder).where(
        DriverOrder.organization_id == org.id, DriverOrder.office_id == office_id,
        DriverOrder.status != "started").order_by(DriverOrder.created_at))
    return [dict(id=o.id, employee_id=o.employee_id, contract_id=o.contract_id, status=o.status,
                 route=o.route, reason=o.history[-1].get("reason") if o.status == "rejected" else None)
            for o in rows if scope.allows(office_id, o.employee_id)]


async def supervisor(db, ctx, office_id, employee_id):
    (await reviewers(db, ctx)).require(office_id, employee_id)


async def assign(db, ctx, order, employee_id):
    if ctx.is_client_viewer:
        from app.driver.portal import client_scope
        member, allowed = await client_scope(db, ctx)
        if order.history or member.driver_role not in ("main", "operations") or order.contract_id not in allowed:
            raise ForbiddenError("Order memerlukan hak PIC klien.")
    else:
        await supervisor(db, ctx, order.office_id, employee_id)
    org = await require_enabled(db, ctx.organization_id)
    person = await db.scalar(select(Employee).where(
        Employee.id == employee_id, Employee.organization_id == org.id, Employee.deleted_at.is_(None),
        Employee.service_line == "driver", Employee.status == "active", Employee.employment_status == "active"))
    ids, available = await placements(db, org, employee_id, utcnow().astimezone(ZoneInfo(org.timezone)).date())
    contract = available.get(order.contract_id)
    if (not person or not person.user_id or person.user_id == ctx.user.id or order.office_id not in ids or bool(order.contract_id) != bool(available)
            or order.contract_id and (not contract or contract[0].office_id != order.office_id)):
        raise ForbiddenError("Pengemudi atau penempatan tidak tersedia.")
    from app.services.qualifications import require_for_duty
    await require_for_duty(db, org.id, employee_id, "driver", order.office_id, None, utcnow().astimezone(ZoneInfo(org.timezone)).date())
    order.employee_id = employee_id
    order.status = "pending"
    order.history = [*order.history, dict(action="assign", employee=str(employee_id),
                                         user=str(ctx.user.id), at=utcnow().isoformat())]
    db.add(order)
    db.add(PolicyNotice(organization_id=org.id, user_id=person.user_id, event=f"order:{order.id}:{len(order.history)}",
                        message="Order baru tersedia. Buka tab Order Driver.", email_pending=False, push_pending=True))
    result = dict(id=order.id, status=order.status)
    await db.commit()
    return result


@router.post("/orders", status_code=201)
async def create_order(payload: Order, ctx=context, db=database):
    order = DriverOrder(id=uuid4(), organization_id=ctx.organization_id, created_by=ctx.user.id,
                        office_id=payload.office_id, contract_id=payload.contract_id,
                        route=payload.route.model_dump(), history=[])
    return await assign(db, ctx, order, payload.employee_id)


async def locked_order(db, ctx, key, employee_id=None):
    order = await db.scalar(select(DriverOrder).where(DriverOrder.organization_id == ctx.organization_id,
                                                     DriverOrder.id == key).with_for_update())
    if not order or employee_id and order.employee_id != employee_id:
        raise ForbiddenError("Order tidak tersedia.")
    return order


@router.post("/orders/{key}/assign")
async def reassign(key: UUID, payload: Assignment, ctx=context, db=database):
    order = await locked_order(db, ctx, key)
    await supervisor(db, ctx, order.office_id, order.employee_id)
    if order.status == "started":
        raise ConflictError("Order sudah dijalankan.")
    if order.employee_id == payload.employee_id and order.status == "reassign":
        raise ConflictError("Pilih pengganti di klien asal.")
    return await assign(db, ctx, order, payload.employee_id)


@router.post("/orders/{key}/decision")
async def decide(key: UUID, payload: Decision, ctx=context, db=database):
    person, org = await driver(db, ctx)
    order = await locked_order(db, ctx, key, person.id)
    ids, contracts = await placements(db, org, person.id, utcnow().astimezone(ZoneInfo(org.timezone)).date())
    if order.office_id not in ids or bool(contracts) != bool(order.contract_id) or order.contract_id and order.contract_id not in contracts:
        raise ForbiddenError("Penempatan tidak aktif.")
    if order.status != "pending":
        raise ConflictError("Order sudah ditanggapi.")
    if payload.choice == "reject" and not payload.reason:
        raise ValidationError("Alasan penolakan wajib diisi.")
    order.status = "accepted" if payload.choice == "accept" else "rejected"
    order.history = [*order.history, dict(action=order.status, reason=payload.reason,
                                         user=str(ctx.user.id), at=utcnow().isoformat())]
    scope = await reviewers(db, ctx)
    recipients, _ = scope.recipients(order.office_id, order.employee_id)
    for user in recipients:
        db.add(PolicyNotice(organization_id=org.id, user_id=user,
            event=f"order:{order.id}:{len(order.history)}", email_pending=False, push_pending=True,
            message="Driver menerima order." if order.status == "accepted" else "Driver menolak order. Periksa alasannya."))
    result = dict(status=order.status)
    await db.commit()
    return result


def validate_plan(record, available, contract_id, route, linked):
    client = (record.policy_snapshot or {}).get("driver_client")
    if contract_id:
        if contract_id not in available or str(available[contract_id][0].client_company_id) != client:
            raise ForbiddenError("Kontrak di luar periode kerja.")
    elif available or client:
        raise ForbiddenError("Pilih penempatan klien.")
    if not linked and not route.get("instructed_by"):
        raise ValidationError("Pemberi instruksi wajib diisi.")


def validate_vehicle(vehicle, record, office_id, client_id):
    if (vehicle.office_id and vehicle.office_id != office_id or vehicle.client_id != client_id
            or vehicle.status == "temporary" and vehicle.details.get("approved_for") != str(record.id)):
        raise ForbiddenError("Kendaraan di luar penempatan atau belum disetujui.")


async def reserve(db, org_id, vehicle_id):
    vehicle = await db.scalar(select(DriverVehicle).where(
        DriverVehicle.organization_id == org_id, DriverVehicle.id == vehicle_id).with_for_update())
    if not vehicle:
        raise ForbiddenError("Kendaraan tidak tersedia.")
    if await db.scalar(select(DriverTrip.id).where(DriverTrip.vehicle_id == vehicle_id, DriverTrip.ended_at.is_(None))):
        raise ConflictError("Kendaraan sedang digunakan.")
    return vehicle


@router.post("/trips", status_code=201)
async def start(payload: Start, ctx=context, db=database):
    person, org = await driver(db, ctx)
    now = utcnow()
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    record = await get_open_record(db, org.id, person.id, on_date=today, for_update=True)
    if (not record or record.check_in_status != "accepted" or record.check_out_status == "pending_review"
            or record.service_line_at_entry != "driver" or not (record.policy_snapshot or {}).get("driver_location")):
        raise ConflictError("Absen masuk Driver terlebih dahulu.")
    await require_closed_break(db, record)
    if payload.order_id and payload.previous_id:
        raise ValidationError("Pilih satu sumber perjalanan.")
    contract_id = payload.contract_id
    office_id = record.office_id
    if payload.order_id:
        order = await locked_order(db, ctx, payload.order_id, person.id)
        if order.status != "accepted":
            raise ConflictError("Terima order sebelum memulai perjalanan.")
        order.status = "started"
        route, contract_id, office_id = order.route, order.contract_id, order.office_id
    elif payload.previous_id:
        old = await db.scalar(select(DriverTrip).where(DriverTrip.id == payload.previous_id,
            DriverTrip.employee_id == person.id, DriverTrip.organization_id == org.id).with_for_update())
        if not old or old.status != "interrupted" or old.vehicle_id == payload.vehicle_id:
            raise ConflictError("Pilih perjalanan terhenti dan kendaraan pengganti.")
        route, contract_id, office_id = old.route, old.contract_id, old.office_id
    else:
        if not payload.route:
            raise ConflictError("Order atau rincian perjalanan diperlukan.")
        route = payload.route.model_dump()
    ids, available = await placements(db, org, person.id, today)
    validate_plan(record, available, contract_id, route, payload.order_id or payload.previous_id)
    client_id = None
    if contract_id:
        if contract_id not in available:
            raise ForbiddenError("Penempatan tidak aktif.")
        contract, _ = available[contract_id]
        office_id, client_id = contract.office_id, contract.client_company_id
    if office_id not in ids and (contract_id or office_id != record.office_id):
        raise ForbiddenError("Lokasi di luar penempatan.")
    from app.services.qualifications import require_for_duty
    await require_for_duty(db, org.id, person.id, "driver", office_id, None, today)
    rules = Rules.model_validate(scoped_settings(org.driver_settings, office_id, person.position_id))
    if not payload.order_id and not payload.previous_id and not rules.spontaneous:
        raise ConflictError("Order perjalanan diperlukan.")
    vehicle = await reserve(db, org.id, payload.vehicle_id)
    validate_vehicle(vehicle, record, office_id, client_id)
    license_row = await db.scalar(select(DriverLicense).where(DriverLicense.organization_id == org.id,
        DriverLicense.employee_id == person.id).with_for_update())
    error = eligibility(license_row, vehicle, rules, today, record.id)
    if error:
        raise ConflictError(error)
    mismatch = vehicle.odometer is not None and vehicle.odometer != payload.km
    if mismatch and not payload.reason:
        raise ValidationError("Jelaskan selisih odometer dengan catatan terakhir.")
    key = uuid4()
    now = utcnow()
    trip = DriverTrip(id=key, organization_id=org.id, employee_id=person.id, attendance_id=record.id,
        office_id=office_id, vehicle_id=vehicle.id, contract_id=contract_id, order_id=payload.order_id,
        previous_id=payload.previous_id, status="driving", started_at=now, start_km=payload.km,
        route=dict(route, plate=vehicle.plate, signature_required=client_id in rules.signature_clients,
                   max_distance_km=rules.max_distance_km, trip_minutes=rules.trip_minutes),
        events=[payload.point.event("start", now, reason=payload.reason, previous_km=vehicle.odometer)],
        flags=["odometer"] if mismatch else [], start_photo=seal(payload.photo, f"start:{org.id}:{key}"))
    db.add(trip)
    try:
        if mismatch:
            await notify_trip(db, trip, "odometer", "Odometer awal berbeda. Periksa perjalanan Driver.")
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ConflictError("Perjalanan sudah dimulai.") from None
    return dict(id=key, status="driving")


async def active(db, ctx, key):
    person, org = await driver(db, ctx)
    trip = await db.scalar(select(DriverTrip).where(DriverTrip.id == key, DriverTrip.organization_id == org.id,
        DriverTrip.employee_id == person.id, DriverTrip.ended_at.is_(None)).with_for_update())
    if not trip:
        raise ConflictError("Perjalanan aktif tidak ditemukan.")
    return trip


@router.post("/trips/{key}/events")
async def step(key: UUID, payload: Step, ctx=context, db=database):
    trip = await active(db, ctx, key)
    action = payload.action
    if (trip.status == "waiting") != (action == "resume"):
        raise ConflictError("Status perjalanan berubah.")
    if action == "stop" and not payload.label:
        raise ValidationError("Tuliskan titik singgah.")
    trip.events = [*trip.events, payload.point.event(action, utcnow(), label=payload.label)]
    trip.status = "waiting" if action == "wait" else "driving"
    result = dict(status=trip.status)
    await db.commit()
    return result


@router.post("/trips/{key}/finish")
async def finish(key: UUID, payload: Finish, ctx=context, db=database):
    trip = await active(db, ctx, key)
    now = utcnow()
    interrupted = payload.action == "interrupt"
    if interrupted and not payload.reason:
        raise ValidationError("Jelaskan alasan perjalanan terhenti.")
    if not interrupted and (trip.status == "waiting" or payload.km is None):
        raise ConflictError("Lanjutkan perjalanan dan isi odometer akhir.")
    if payload.km is not None and payload.km < trip.start_km:
        raise ValidationError("Odometer akhir lebih kecil dari angka awal.")
    if not interrupted and trip.route["signature_required"]:
        if not payload.signature:
            raise ValidationError("Tanda tangan penumpang wajib diisi.")
        trip.signature = seal(payload.signature, f"signature:{trip.organization_id}:{key}")
    trip.end_photo = seal(payload.photo, f"end:{trip.organization_id}:{key}")
    trip.events = [*trip.events, payload.point.event(payload.action, now, reason=payload.reason)]
    trip.ended_at, trip.end_km = now, payload.km
    trip.status = "interrupted" if interrupted else "completed"
    flags = list(trip.flags)
    if interrupted:
        flags.append("interrupted")
    if now - trip.started_at > timedelta(minutes=trip.route["trip_minutes"]):
        flags.append("duration")
    if payload.km is not None:
        if payload.km - trip.start_km > trip.route["max_distance_km"]:
            flags.append("distance")
        vehicle = await db.get(DriverVehicle, trip.vehicle_id, with_for_update=True)
        vehicle.odometer = payload.km
        vehicle.version += 1
    if interrupted:
        await notify_trip(db, trip, "interrupted", "Perjalanan Driver terhenti. Periksa kondisi pengemudi.")
    await warn_expired_license(db, trip, await require_enabled(db, trip.organization_id), now)
    trip.flags = sorted(set(flags))
    result = dict(status=trip.status, flags=trip.flags)
    await db.commit()
    return result


async def options(db, org, person, today):
    try:
        ids, contracts = await placements(db, org, person.id, today)
    except ConflictError:
        return dict(organization_id=org.id, spontaneous=False, temporary=False, contracts=[], vehicles=[],
                    orders=[], next_order=None)
    clients = [c.client_company_id for c, _ in contracts.values()]
    vehicles = await db.scalars(select(DriverVehicle).where(
        DriverVehicle.organization_id == org.id, DriverVehicle.status.in_(("active","temporary")),
        or_(DriverVehicle.office_id.is_(None), DriverVehicle.office_id.in_(ids)),
        DriverVehicle.client_id.in_(clients) if clients else DriverVehicle.client_id.is_(None),
        ~DriverVehicle.id.in_(select(DriverTrip.vehicle_id).where(DriverTrip.ended_at.is_(None))),
    ).order_by(DriverVehicle.plate))
    orders = await db.scalars(select(DriverOrder).where(
        DriverOrder.organization_id == org.id, DriverOrder.employee_id == person.id,
        DriverOrder.office_id.in_(ids), DriverOrder.status.in_(("pending", "accepted")),
        DriverOrder.contract_id.in_(contracts.keys()) if contracts else DriverOrder.contract_id.is_(None)
    ).order_by(DriverOrder.created_at))
    record = await get_open_record(db, org.id, person.id, on_date=today)
    vehicles = [v for v in vehicles if v.status == "active" or record and v.details.get("approved_for") == str(record.id)]
    queue = [dict(o.route, id=o.id, status=o.status, contract_id=o.contract_id) for o in orders]
    rules = Rules.model_validate(org.driver_settings or {})
    return dict(organization_id=org.id, spontaneous=rules.spontaneous, temporary=rules.temporary,
                vehicles=[dict(id=v.id, plate=v.plate, km=v.odometer) for v in vehicles],
                contracts=[dict(id=c.id, name=name, reference=c.contract_reference) for c, name in contracts.values()],
                orders=queue, next_order=queue[0] if queue else None)


def summarize(trips, now, work):
    driving = waiting = distance = 0
    history = []
    active_trip = None
    replaced = {t.previous_id for t in trips}
    for t in trips:
        end = t.ended_at or now
        seconds = max(0, (end - t.started_at).total_seconds())
        pauses = 0
        for i, event in enumerate(t.events):
            if event["action"] == "wait":
                resumed = datetime.fromisoformat(t.events[i+1]["at"]) if i+1 < len(t.events) else end
                pauses += (resumed - datetime.fromisoformat(event["at"])).total_seconds()
        rejected = (t.review or {}).get("exception", {}).get("action") == "reject"
        if not rejected:
            driving += max(0, seconds - pauses)
            waiting += pauses
        effective = (t.review or {}).get("effective", {})
        end_km = effective.get("end_km", t.end_km)
        km = end_km - t.start_km if end_km is not None else None
        if not rejected:
            distance += km or 0
        item = dict(t.route | effective, end_km=end_km, review=t.review, id=t.id, status=t.status, start_km=t.start_km, distance_km=km,
                    flags=t.flags, replaceable=t.status == "interrupted" and t.id not in replaced,
                    stops=[e["label"] for e in t.events if e["action"] == "stop"],
                    overdue=bool(t.route.get("estimate_minutes") and seconds > 60*t.route["estimate_minutes"]))
        history.append(item)
        if not t.ended_at:
            active_trip = item
    wait = min(work, int(waiting // 60))
    drive = min(work - wait, int(driving // 60))
    result = dict(trips=history, trip_count=len(history), distance_km=distance, driving_minutes=drive,
                  waiting_minutes=wait, standby_minutes=work-drive-wait, active_trip=active_trip)
    if active_trip:
        result.update(status=active_trip["status"], action=None, break_action=None)
    return result


@router.get("/trips/{key}/evidence/{kind}")
async def evidence(key: UUID, kind: Literal["start", "end", "signature"], ctx=context, db=database):
    from fastapi.responses import JSONResponse

    await require_enabled(db, ctx.organization_id)
    trip = await db.scalar(select(DriverTrip).where(
        DriverTrip.id == key, DriverTrip.organization_id == ctx.organization_id))
    if not trip or ctx.is_client_viewer:
        raise ForbiddenError("Bukti tidak tersedia.")
    if trip.employee_id == ctx.employee_id:
        await driver(db, ctx)
    else:
        await supervisor(db, ctx, trip.office_id, trip.employee_id)
    field = {"start": "start_photo", "end": "end_photo", "signature": "signature"}[kind]
    await db.refresh(trip, [field])
    blob = getattr(trip, field)
    if not blob:
        raise ConflictError("Bukti belum tersedia.")
    photo = unseal(blob, f"{kind}:{trip.organization_id}:{key}")["photo"]
    return JSONResponse({"photo": photo}, headers={"Cache-Control": "private, no-store"})
