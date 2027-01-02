"""Contract policy, rollout checks and employee activities for outsourced drivers."""

from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import or_, select

from app.biometrics.services._common import utcnow
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.capacity import conflict_day
from app.driver.placements import at_site, contracts
from app.driver.policy import require_driver_admin, require_enabled
from app.driver.trips import driver
from app.models.entities import (
    AttendanceBreak,
    DriverLicense,
    DriverOrder,
    DriverPermit,
    DriverPlacement,
    DriverTrip,
    Employee,
    Organization,
)
from app.models.entities import AttendanceRecord as Record
from app.models.entities import ClientServiceContract as Contract
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit

router = APIRouter()
context = Depends(get_tenant_context)
database = Depends(get_db)
root = "/organizations/{organization_id}/outsourcing"


DEFAULT_BKO_REST_MINUTES = 8 * 60


class Terms(BaseModel, extra="forbid", str_strip_whitespace=True):
    effective: date
    version: int = Field(ge=0)
    positions: int = Field(gt=0, le=100000)
    classes: list[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=24, to_upper=True),
        ]
    ] = Field(min_length=1, max_length=20)
    supervisor: UUID
    activity: bool = True
    replacement: bool = False
    bko_approval: bool = False
    bko_rest_minutes: int = Field(default=DEFAULT_BKO_REST_MINUTES, ge=1, le=1440)
    normal_minutes: int = Field(default=480, ge=1, le=1440)
    break_mode: Literal["manual", "automatic"] = "manual"
    break_minutes: int = Field(default=0, ge=0, le=1440)
    max_minutes: int = Field(default=720, ge=1, le=1440)
    consecutive_days: int | None = Field(default=None, ge=2, le=31, strict=True)
    settlement_days: int = Field(default=30, ge=0, le=365)
    rate: int | None = Field(default=None, ge=0, le=1000000000)
    overtime_rate: int | None = Field(default=None, ge=0, le=1000000000)
    cutoff: int = Field(default=31, ge=1, le=31)
    reason: str = Field(min_length=3, max_length=300)


def effective(contract, day):
    return next(
        (p for p in reversed(contract.driver_policies or []) if p["effective"] <= day.isoformat()),
        None,
    )


def entry_policy(contract, row):
    version = ((row.policy_snapshot or {}).get("driver_terms") or {}).get("version")
    if version is None:
        return effective(contract, row.attendance_date)
    return next((p for p in contract.driver_policies if p["version"] == version), None)


def is_cutoff(contract, day):
    from calendar import monthrange

    rule = effective(contract, day)
    return bool(rule and (day == contract.end_date or
                day.day == min(rule["cutoff"], monthrange(day.year, day.month)[1])))


def eligible(license, terms, day):
    return bool(
        license
        and terms
        and license.expires_on >= day
        and license.license_class in terms["classes"]
    )


async def fleet_only(ctx=context, db=database):
    if await db.scalar(
        select(Organization.driver_outsourcing).where(Organization.id == ctx.organization_id)
    ):
        raise ForbiddenError("Fitur perjalanan tidak tersedia untuk Driver outsourcing.")


async def supervisors(db, org, office):
    from app.models.entities import Role, User, UserRole

    incompatible = (
        select(UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserRole.organization_id == org.id,
            or_(
                Role.name.in_(("client_viewer", "auditor")),
                (Role.name == "hr_admin") & UserRole.office_id.is_(None),
            ),
        )
    )
    rows = await db.execute(
        select(User.id, User.full_name)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            User.organization_id == org.id,
            User.is_active,
            UserRole.organization_id == org.id,
            Role.name == "supervisor",
            User.id.not_in(incompatible),
            or_(UserRole.office_id.is_(None), UserRole.office_id == office),
        )
        .distinct()
    )
    return {str(k): v for k, v in rows}


def rollout_allowed(organization_id: UUID) -> bool:
    settings = get_settings()
    pilots = settings.driver_outsourcing_pilot_ids
    if not pilots and settings.app_env.strip().lower() in {"development", "test"}:
        return True
    return organization_id in pilots


async def readiness(db, org):
    today = utcnow().astimezone(ZoneInfo(org.timezone)).date()
    rows = await db.execute(
        contracts(org.id).where(or_(Contract.end_date.is_(None), Contract.end_date >= today))
    )
    people = set(
        await db.scalars(
            select(Employee.id).where(
                Employee.organization_id == org.id,
                Employee.service_line == "driver",
                Employee.status == "active",
                Employee.employment_status == "active",
                Employee.deleted_at.is_(None),
            )
        )
    )
    placed = {}
    placement_ends = {}
    active_contracts = []
    licenses = {
        row.employee_id: row for row in await db.scalars(select(DriverLicense).where(
            DriverLicense.organization_id == org.id, DriverLicense.employee_id.in_(people),
        ))
    }
    reserve = False
    for p in await db.scalars(
        select(DriverPlacement).where(
            DriverPlacement.organization_id == org.id,
            or_(DriverPlacement.end_date.is_(None), DriverPlacement.end_date >= today),
        )
    ):
        reserve |= p.reserve
        if p.employee_id in people and p.start_date <= today and p.applied_at:
            placed[p.employee_id] = (p.client_id, p.contract_ids)
            placement_ends[p.employee_id] = p.end_date
    sites = []
    blocked = []
    if not org.driver_outsourcing and not rollout_allowed(org.id):
        blocked.append("Organisasi belum terdaftar untuk aktivasi setelah verifikasi P0.")
    covered = set()
    for c, company, office in rows:
        current = effective(c, max(today, c.start_date))
        if current and (day := await conflict_day(db, c, max(today, c.start_date))):
            blocked.append(f"{company} · {office} melebihi kapasitas pada {day}.")
        assigned = {
            k for k, (company_id, ids) in placed.items()
            if c.start_date <= today and company_id == c.client_company_id and str(c.id) in ids
        }
        if c.start_date <= today and current:
            active_contracts.append((c, current, assigned))
            invalid = sum(not eligible(licenses.get(person), current, today) for person in assigned)
            if invalid:
                blocked.append(f"{company} · {office} memiliki {invalid} SIM tidak sesuai atau kedaluwarsa.")
        if c.start_date <= today:
            covered.update(assigned)
        sites.append(
            dict(
                id=c.id,
                name=f"{company} · {office}",
                filled=len(assigned),
                terms=current,
                supervisors=await supervisors(db, org, c.office_id),
                version=len(c.driver_policies or []),
                latest=(c.driver_policies or [None])[-1],
                start=c.start_date,
                end=c.end_date,
            )
        )
    if org.driver_outsourcing:
        from app.driver.position_metrics import position_metrics

        daily = await position_metrics(db, org.id, today, active_contracts, placement_ends)
        for site in sites:
            site["metrics"] = daily.get(site["id"])
    if not active_contracts or any(not s["terms"] for s in sites):
        blocked.append("Lengkapi kebijakan setiap kontrak aktif.")
    if any(s["terms"] and s["terms"].get("supervisor") not in s["supervisors"] for s in sites):
        blocked.append("Tetapkan supervisor aktif untuk setiap kontrak.")
    if reserve:
        blocked.append("Selesaikan penempatan cadangan.")
    if people - covered:
        blocked.append(f"{len(people - covered)} driver aktif belum memiliki penempatan.")
    for table, condition, label in (
        (
            Record,
            (
                Record.actual_check_in.is_not(None)
                & Record.actual_check_out.is_(None)
                & (Record.service_line_at_entry == "driver")
                & (Record.attendance_status != "rejected")
            ),
            "absensi",
        ),
        (DriverTrip, DriverTrip.ended_at.is_(None), "perjalanan"),
        (DriverPermit, DriverPermit.state.in_(("issued", "driving", "waiting")), "izin luring"),
        (DriverOrder, DriverOrder.status.in_(("pending", "accepted", "reassign")), "order"),
    ):
        if await db.scalar(
            select(table.id).where(table.organization_id == org.id, condition).limit(1)
        ):
            blocked.append(f"Selesaikan {label} aktif.")
    return dict(enabled=org.driver_outsourcing, contracts=sites, blockers=blocked, today=today, unique_drivers=len(covered), unplaced=len(people-covered))


@router.get(root)
async def preview(organization_id: UUID, ctx=context, db=database):
    require_driver_admin(ctx, organization_id)
    return dict(
        await readiness(db, await require_enabled(db, organization_id)),
        can_activate=ctx.is_super_admin and rollout_allowed(organization_id),
    )


@router.put(root + "/contracts/{key}")
async def configure(
    organization_id: UUID, key: UUID, payload: Terms, request: Request, ctx=context, db=database
):
    require_driver_admin(ctx, organization_id)
    org = await require_enabled(db, organization_id)
    await db.refresh(org, with_for_update=True)
    c = await db.scalar(contracts(org.id).where(Contract.id == key).with_for_update(of=Contract))
    if not c:
        raise ForbiddenError("Kontrak tidak tersedia.")
    if str(payload.supervisor) not in await supervisors(db, org, c.office_id):
        raise ForbiddenError("Supervisor di luar cakupan kontrak.")
    history = c.driver_policies or []
    if len(history) != payload.version:
        raise ConflictError("Versi berubah, muat ulang.")
    today = utcnow().astimezone(ZoneInfo(org.timezone)).date()
    if payload.effective < max(today, c.start_date) or (
        c.end_date and payload.effective > c.end_date
    ):
        raise ValidationError("Tanggal efektif di luar periode.")
    if history and payload.effective.isoformat() < history[-1]["effective"]:
        raise ConflictError("Kebijakan berikutnya sudah dijadwalkan.")
    if (payload.rate is None) != (payload.overtime_rate is None):
        raise ValidationError("Isi kedua tarif atau kosongkan keduanya.")
    if payload.break_mode == "automatic" and not payload.break_minutes:
        raise ValidationError("Durasi istirahat otomatis wajib diisi.")
    entry = payload.model_dump(mode="json") | dict(version=len(history) + 1, actor=str(ctx.user.id))
    if history and "consecutive_days" not in payload.model_fields_set:
        entry["consecutive_days"] = history[-1].get("consecutive_days")
    if history and "bko_rest_minutes" not in payload.model_fields_set:
        entry["bko_rest_minutes"] = history[-1].get("bko_rest_minutes", DEFAULT_BKO_REST_MINUTES)
    if org.driver_outsourcing:
        day = await conflict_day(db, c, payload.effective, policies=[*history, entry])
        if day:
            raise ConflictError(f"Jumlah penempatan melebihi kebutuhan pada {day}.")
    c.driver_policies = [*history, entry]
    await log_audit(
        db,
        ctx,
        action="driver.contract_policy",
        resource_type="contract",
        resource_id=c.id,
        organization_id=org.id,
        request=request,
        before=history[-1] if history else None,
        after=entry,
    )
    await db.commit()
    return entry


@router.put(root)
async def activate(organization_id: UUID, request: Request, ctx=context, db=database):
    if not ctx.is_super_admin:
        raise ForbiddenError("Hanya Super Admin dapat mengaktifkan mode outsourcing.")
    org = await require_enabled(db, organization_id)
    await db.refresh(org, with_for_update=True)
    if not org.driver_outsourcing:
        check = await readiness(db, org)
        if check["blockers"]:
            raise ConflictError(" ".join(check["blockers"]))
        org.driver_outsourcing = True
        settings = dict(org.driver_settings or {})
        categories = [v for v in settings.get("categories", []) if v != "Penempatan klien"]
        settings["categories"] = list(
            dict.fromkeys(
                categories + ["Direksi", "Operasional", "Antar-Jemput", "Logistik", "Lainnya"]
            )
        )[:50]
        settings["version"] = settings.get("version", 0) + 1
        org.driver_settings = settings
        await log_audit(
            db,
            ctx,
            action="driver.outsourcing_enabled",
            resource_type="organization",
            resource_id=org.id,
            organization_id=org.id,
            request=request,
            after={"outsourcing": True},
        )
        await db.commit()
    return {"enabled": True}


class Activity(BaseModel, extra="forbid"):
    attendance_id: UUID
    action: Literal["start", "finish", "travel", "local"]
    version: int = Field(ge=0)
    finished_at: datetime | None = None


def running(record):
    items = (record.driver_activities or {}).get("sessions", [])
    return bool(items and not items[-1].get("end") and not record.actual_check_out)


def durations(record, now, work):
    end = record.actual_check_out or now
    sessions = (record.driver_activities or {}).get("sessions", [])
    seconds = 0
    for item in sessions:
        finish = min(end, datetime.fromisoformat(item["end"])) if item.get("end") else end
        start = max(record.actual_check_in, datetime.fromisoformat(item["start"]))
        seconds += max(0, (finish - start).total_seconds())
    duty = min(work, int(seconds // 60))
    return dict(duty_minutes=duty, standby_minutes=work - duty)


@router.post("/activity")
async def activity(payload: Activity, request: Request, ctx=context, db=database):
    return await record_activity(db, ctx, request, payload)


class SignedActivity(BaseModel, extra="forbid"):
    signed_capture: str = Field(min_length=1, max_length=1024)
    signature: str = Field(min_length=1, max_length=256)


class Capture(Activity):
    captured_at: datetime


@router.post("/activity/sync")
async def sync(payload: SignedActivity, request: Request, ctx=context, db=database):
    from pydantic import ValidationError as Invalid

    from app.attendance.services.offline_grants import verify_signature
    from app.driver.offline import device

    person, _ = await driver(db, ctx)
    _, public = await device(db, request, person)
    try:
        event = Capture.model_validate_json(payload.signed_capture)
    except Invalid:
        raise ValidationError("Aktivitas tidak valid.") from None
    digest = sha256(payload.signed_capture.encode()).hexdigest()
    if verify_signature(public, event.attendance_id, digest, payload.signature):
        raise ForbiddenError("Tanda tangan perangkat tidak sah.")
    return await record_activity(db, ctx, request, event, digest)


async def record_activity(db, ctx, request, payload, digest=None):
    person, org = await driver(db, ctx)
    row = await db.scalar(
        select(Record)
        .where(
            Record.id == payload.attendance_id,
            Record.organization_id == org.id,
            Record.employee_id == person.id,
            Record.service_line_at_entry == "driver",
        )
        .with_for_update()
    )
    if (
        not row
        or not org.driver_outsourcing
        or not (row.policy_snapshot or {}).get("driver_outsourcing")
    ):
        raise ForbiddenError("Sesi Driver tidak tersedia.")
    data = dict(row.driver_activities or {})
    if digest and digest in data.get("receipts", []):
        return {"version": payload.version + 1}
    if (
        not row.actual_check_in
        or row.actual_check_out
        or row.check_in_status != "accepted"
        or row.check_out_status == "pending_review"
    ):
        raise ConflictError("Sesi kerja tidak aktif.")
    now = received = utcnow()
    if digest:
        from app.core.config import get_settings

        rules = row.policy_snapshot
        window = min(
            1440,
            rules.get("offline_window_minutes", 0),
            get_settings().attendance_offline_window_minutes,
        )
        now = payload.captured_at
        if (
            not rules.get("allow_offline_submission")
            or not now.tzinfo
            or now > received
            or received - now > timedelta(minutes=window)
        ):
            raise ConflictError("Di luar jendela sinkronisasi.")
        data["receipts"] = [*data.get("receipts", []), digest]
    if data.get("version", 0) != payload.version:
        raise ConflictError("Aktivitas sudah berubah. Muat ulang.")
    items = list(data.get("sessions", []))
    if row.attendance_status == "rejected" or now < row.actual_check_in:
        raise ConflictError("Periode kerja tidak valid.")
    if payload.action in ("travel", "local"):
        data["travel"] = payload.action == "travel"
    elif payload.action == "start":
        if items and items[-1].get("end") and datetime.fromisoformat(items[-1]["end"]) > now:
            raise ConflictError("Aktivitas bertumpang tindih.")
        if not row.policy_snapshot["driver_activity"] or running(row):
            raise ConflictError("Tidak dapat memulai tugas.")
        if await db.scalar(
            select(AttendanceBreak.id)
            .where(
                AttendanceBreak.attendance_record_id == row.id,
                AttendanceBreak.organization_id == org.id,
                or_(
                    AttendanceBreak.status == "open",
                    (AttendanceBreak.status == "closed") & (AttendanceBreak.ended_at > now),
                ),
            )
            .limit(1)
        ):
            raise ConflictError("Selesaikan istirahat dahulu.")
        today = now.astimezone(ZoneInfo(org.timezone)).date()
        _, c = await at_site(db, org.id, person.id, row.office_id, today)
        if not c or str(c.id) != row.policy_snapshot["driver_contract"]:
            raise ConflictError("Penempatan tidak berlaku.")
        license = await db.scalar(
            select(DriverLicense).where(
                DriverLicense.organization_id == org.id, DriverLicense.employee_id == person.id
            )
        )
        if not eligible(license, row.policy_snapshot["driver_terms"], today):
            raise ConflictError("SIM belum sesuai atau kedaluwarsa.")
        items.append(dict(start=now.isoformat()))
    else:
        if not running(row):
            raise ConflictError("Tidak ada tugas aktif.")
        end = payload.finished_at or now
        if not end.tzinfo or not datetime.fromisoformat(items[-1]["start"]) <= end <= now:
            raise ValidationError("Periksa waktu selesai.")
        items[-1] = dict(items[-1], end=end.isoformat(), recorded_at=received.isoformat())
    row.driver_activities = dict(data, sessions=items, version=payload.version + 1)
    await log_audit(
        db,
        ctx,
        action="driver.activity",
        resource_type="attendance_record",
        resource_id=row.id,
        organization_id=org.id,
        request=request,
        after=payload.model_dump(mode="json"),
    )
    await db.commit()
    return {"version": payload.version + 1}


async def require_qualified(db, ctx, contract, employee_id, day):
    if not contract:
        raise ConflictError("Kontrak tidak tersedia.")
    terms = effective(contract, day)
    if not ctx.is_super_admin and not any(
        g.organization_id == contract.organization_id and g.name == "hr_admin" and not g.office_id
        for g in ctx.all_grants
    ):
        from app.driver.scope import reviewers

        scope = await reviewers(db, ctx)
        if (
            not terms
            or terms["supervisor"] != str(ctx.user.id)
            or ctx.user.id not in (scope.office[None] | scope.office[contract.office_id])
        ):
            raise ForbiddenError("Supervisor di luar kontrak.")
    license = await db.scalar(
        select(DriverLicense).where(
            DriverLicense.organization_id == contract.organization_id,
            DriverLicense.employee_id == employee_id,
        )
    )
    if not eligible(license, terms, day):
        raise ConflictError("SIM tidak sesuai dengan persyaratan kontrak.")


class Renewal(BaseModel, extra="forbid", str_strip_whitespace=True):
    license_class: Annotated[str, StringConstraints(min_length=1, max_length=24, to_upper=True)]
    number: str = Field(min_length=1, max_length=64)
    photo: str = Field(min_length=1, max_length=2800000)
    expires_on: date


class Review(BaseModel, extra="forbid", str_strip_whitespace=True):
    id: UUID
    approve: bool
    reason: str = Field(default="", max_length=300)


async def license_row(db, org, employee):
    from sqlalchemy.orm import undefer

    row = await db.scalar(
        select(DriverLicense)
        .options(undefer(DriverLicense.renewal))
        .where(DriverLicense.organization_id == org, DriverLicense.employee_id == employee)
        .with_for_update()
    )
    if not row:
        raise ConflictError("HR harus mencatat SIM awal terlebih dahulu.")
    return row


@router.post("/renewal")
async def renew(payload: Renewal, request: Request, ctx=context, db=database):
    from uuid import uuid4

    from app.driver.registry import seal
    from app.driver.scope import for_organization
    from app.models.entities import PolicyNotice

    person, org = await driver(db, ctx)
    if not org.driver_outsourcing:
        raise ForbiddenError("Mode outsourcing belum aktif.")
    row = await license_row(db, org.id, person.id)
    if row.renewal or payload.expires_on <= max(
        row.expires_on, utcnow().astimezone(ZoneInfo(org.timezone)).date()
    ):
        raise ConflictError("Periksa masa berlaku dan pengajuan yang masih menunggu.")
    key = uuid4()
    info = dict(
        id=str(key),
        number=payload.number,
        expires_on=str(payload.expires_on),
        license_class=payload.license_class,
    )
    row.renewal = seal(payload.photo, f"renewal:{org.id}:{person.id}", info)
    scope = await for_organization(db, org.id)
    for user in scope.hr:
        db.add(
            PolicyNotice(
                organization_id=org.id,
                user_id=user,
                event=f"driver-renewal:{key}",
                message="Pengajuan SIM menunggu verifikasi HR.",
                email_pending=False,
                push_pending=True,
            )
        )
    await log_audit(
        db,
        ctx,
        action="driver.renewal",
        organization_id=org.id,
        resource_type="driver_license",
        resource_id=person.id,
        request=request,
        after={"id": str(key)},
    )
    await db.commit()
    return {"status": "pending"}


async def pending_renewal(db, ctx, org, employee):
    from app.driver.registry import unseal

    require_driver_admin(ctx, org)
    await require_enabled(db, org)
    if ctx.employee_id == employee:
        raise ForbiddenError("Pembaruan pribadi harus diperiksa HR lain.")
    row = await license_row(db, org, employee)
    if not row.renewal:
        raise ConflictError("Pengajuan tidak tersedia.")
    data = unseal(row.renewal, f"renewal:{org}:{employee}")
    return row, {**data["number"], "photo": data["photo"]}


@router.get("/organizations/{organization_id}/renewals/{employee}")
async def review_document(
    organization_id: UUID, employee: UUID, request: Request, ctx=context, db=database
):
    from fastapi.responses import JSONResponse

    _, data = await pending_renewal(db, ctx, organization_id, employee)
    await log_audit(
        db,
        ctx,
        action="driver.renewal_viewed",
        organization_id=organization_id,
        resource_type="driver_license",
        resource_id=employee,
        request=request,
    )
    await db.commit()
    return JSONResponse(data, headers={"Cache-Control": "private, no-store"})


@router.post("/organizations/{organization_id}/renewals/{employee}")
async def review_license(
    organization_id: UUID,
    employee: UUID,
    payload: Review,
    request: Request,
    ctx=context,
    db=database,
):
    from app.driver.registry import seal
    from app.models.entities import DriverDocumentArchive, PolicyNotice

    row, data = await pending_renewal(db, ctx, organization_id, employee)
    if str(payload.id) != data["id"]:
        raise ConflictError("Pengajuan sudah berubah.")
    if payload.approve:
        await db.refresh(row, ["document"])
        db.add(
            DriverDocumentArchive(
                organization_id=organization_id,
                kind="license",
                subject_id=employee,
                version=row.version,
                document=row.document,
            )
        )
        row.document = seal(data["photo"], f"license:{organization_id}:{employee}", data["number"])
        row.license_class = data["license_class"]
        row.expires_on = date.fromisoformat(data["expires_on"])
        row.version += 1
    elif not payload.reason:
        raise ValidationError("Alasan pengembalian wajib diisi.")
    row.renewal = None
    owner = await db.scalar(
        select(Employee.user_id).where(
            Employee.organization_id == organization_id, Employee.id == employee
        )
    )
    if owner:
        db.add(
            PolicyNotice(
                organization_id=organization_id,
                user_id=owner,
                event=f"driver-renewed:{payload.id}",
                message="Pembaruan SIM disetujui."
                if payload.approve
                else "Pembaruan SIM dikembalikan. " + payload.reason,
                email_pending=False,
                push_pending=True,
            )
        )
    await log_audit(
        db,
        ctx,
        action="driver.renewal_reviewed",
        organization_id=organization_id,
        resource_type="driver_license",
        resource_id=employee,
        request=request,
        after=payload.model_dump(mode="json"),
    )
    await db.commit()
    return {"approved": payload.approve}
