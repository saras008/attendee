"""Tenant-scoped fleet and license administration."""
import base64
import json
import os
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import undefer

from app.biometrics.services._common import require_self_employee
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, StorageUnavailableError, ValidationError
from app.driver.policy import LocationRule, require_driver_admin, require_enabled, scoped_settings
from app.models.entities import ClientCompany, DriverDocumentArchive, DriverLicense, DriverVehicle, Employee, Office, Organization
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit
from app.services.photo_storage import decode_photo_base64

router = APIRouter(prefix="/organizations/{organization_id}")
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
ClassName = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=24)]


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    version: int = Field(default=0, ge=0)


class DriverOverride(BaseModel, extra="forbid"):
    office_id: UUID
    position_id: UUID | None = None
    location: LocationRule | None = None
    work_mode: Literal["fixed", "flexible", "order"] | None = None
    normal_minutes: int | None = Field(None, gt=0, le=1440)
    break_mode: Literal["automatic", "manual"] | None = None
    automatic_break_minutes: int | None = Field(None, ge=0, le=1440)
    overtime_minutes: int | None = Field(None, ge=0, le=1440)
    trip_minutes: int | None = Field(None, gt=0)
    max_distance_km: int | None = Field(None, gt=0)
    offline: bool | None = None
    unscheduled: bool | None = None
    spontaneous: bool | None = None
    temporary: bool | None = None


RetentionKind = Literal["odometer", "vehicle", "license", "correction", "emergency", "trip"]


class Rules(Form):
    overrides: list[DriverOverride] = Field(default_factory=list, max_length=500)
    retention_days: dict[RetentionKind, Annotated[int, Field(strict=True, gt=0, le=36500)]] = Field(default_factory=dict)
    categories: list[Label] = Field(default_factory=lambda: ["Operasional", "Direksi", "Penempatan klien"], min_length=1, max_length=50)
    accepted_classes: dict[Label, list[ClassName]] = Field(default_factory=dict, max_length=100)
    location: LocationRule = Field(default_factory=LocationRule)
    work_mode: Literal["fixed", "flexible", "order"] = "fixed"
    normal_minutes: int = Field(default=480, gt=0, le=1440)
    automatic_break_minutes: int = Field(default=0, ge=0, le=1440)
    break_mode: Literal["manual", "automatic"] = "manual"
    overtime_minutes: int = Field(default=30, ge=0, le=1440)
    trip_minutes: int = Field(default=480, gt=0)
    max_distance_km: int = Field(default=500, gt=0)
    signature_clients: list[UUID] = Field(default_factory=list, max_length=500)
    spontaneous: bool = True
    temporary: bool = False
    offline: bool = False
    unscheduled: bool = False

    @field_validator("accepted_classes")
    @classmethod
    def validate_classes(cls, value):
        if any(not classes or len(classes) > 30 for classes in value.values()):
            raise ValueError("Isi golongan SIM untuk setiap jenis kendaraan")
        return value


class Identification(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    plate: str = Field(max_length=30)
    model: Label

    @field_validator("plate")
    @classmethod
    def normalize(cls, value):
        plate = "".join(value.upper().split())
        if not plate.isascii() or not plate.isalnum() or not 2 <= len(plate) <= 20:
            raise ValueError("Nomor polisi tidak valid")
        return plate


class Vehicle(Form, Identification):
    responsible: Label | None = None
    brand: Label
    kind: Label
    year: int | None = Field(None, ge=1900, le=2100)
    color: Label | None = None
    ownership: Literal["company", "client", "rental", "private"]
    status: Literal["active", "maintenance", "inactive"]
    office_id: UUID | None = None
    client_id: UUID | None = None
    photo: str | None = Field(None, max_length=2800000)

class License(Form):
    category: Label
    license_class: ClassName
    expires_on: date
    number: str = Field(min_length=1, max_length=64)
    photo: str = Field(min_length=1, max_length=2800000)


async def admin(organization_id: UUID, ctx=Depends(get_tenant_context), db=Depends(get_db)):
    require_driver_admin(ctx, organization_id)
    await require_enabled(db, organization_id)
    return ctx


def cipher():
    try:
        key = base64.b64decode(get_settings().driver_document_key or "", validate=True)
        if len(key) != 32:
            raise ValueError
        return AESGCM(key)
    except ValueError:
        raise StorageUnavailableError("Kunci dokumen Driver belum dikonfigurasi") from None


def seal(photo, scope, number=None):
    decoded = decode_photo_base64(photo)
    if not decoded:
        raise ValidationError("Foto wajib diisi")
    raw, mime = decoded
    body = json.dumps({"number": number, "photo": f"data:{mime};base64,{base64.b64encode(raw).decode()}"}).encode()
    nonce = os.urandom(12)
    return nonce + cipher().encrypt(nonce, body, scope.encode())


def unseal(blob, scope):
    try:
        return json.loads(cipher().decrypt(blob[:12], blob[12:], scope.encode()))
    except InvalidTag:
        raise StorageUnavailableError("Dokumen tidak dapat dibuka") from None


def check_version(expected, current):
    if expected != current:
        raise ConflictError("Data berubah. Muat ulang sebelum menyimpan.")


async def write_audit(db, ctx, request, org, action, resource, key, **changes):
    await log_audit(db, ctx, action=f"driver.{action}", resource_type=resource,
                    organization_id=org, resource_id=key, request=request, after=changes)
    await db.commit()


@router.get("/registry")
async def registry(organization_id: UUID, ctx=Depends(admin), db=Depends(get_db)):
    org = await db.get(Organization, organization_id)
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(org.timezone)).date()
    rules = Rules.model_validate(org.driver_settings or {})
    people = await db.execute(select(
        Employee.id, Employee.full_name, Employee.employee_number, DriverLicense.category,
        DriverLicense.license_class, DriverLicense.expires_on, DriverLicense.version,
        DriverLicense.renewal.is_not(None).label("pending_renewal"),
    ).outerjoin(DriverLicense, (DriverLicense.employee_id == Employee.id) &
                (DriverLicense.organization_id == organization_id)).where(
        Employee.organization_id == organization_id, Employee.service_line == "driver",
        Employee.deleted_at.is_(None), Employee.status == "active",
        Employee.employment_status != "terminated").order_by(Employee.full_name))
    vehicles = await db.execute(select(DriverVehicle, DriverVehicle.photo.is_not(None)).where(
        DriverVehicle.organization_id == organization_id).order_by(DriverVehicle.plate))
    offices = await db.execute(select(Office.id, Office.name).where(
        Office.organization_id == organization_id, Office.deleted_at.is_(None), Office.status == "active"))
    clients = await db.execute(select(ClientCompany.id, ClientCompany.name).where(
        ClientCompany.organization_id == organization_id, ClientCompany.status == "active"))
    return {
        "settings": rules, "today": today, "outsourcing": org.driver_outsourcing,
        "offices": offices.mappings().all(), "clients": clients.mappings().all(),
        "drivers": [dict(row, days_left=(row.expires_on - today).days if row.expires_on else None)
                    for row in people.mappings()],
        "vehicles": [] if org.driver_outsourcing else [dict(v.details, id=v.id, plate=v.plate, status=v.status, version=v.version,
                          office_id=v.office_id, client_id=v.client_id, odometer=v.odometer, has_photo=has_photo) for v, has_photo in vehicles],
    }


@router.put("/settings")
async def settings(organization_id: UUID, payload: Rules, request: Request,
                   ctx=Depends(admin), db=Depends(get_db)):
    org = await db.get(Organization, organization_id, with_for_update=True, populate_existing=True)
    check_version(payload.version, (org.driver_settings or {}).get("version", 0))
    from app.attendance.services.policy_versions import validate_scope

    if org.driver_outsourcing:
        prior = Rules.model_validate(org.driver_settings or {})
        for key in ("accepted_classes", "signature_clients", "trip_minutes", "max_distance_km", "spontaneous", "temporary"):
            setattr(payload, key, getattr(prior, key))
    for field in ("overrides", "retention_days"):
        if field not in payload.model_fields_set:
            setattr(payload, field, getattr(Rules.model_validate(org.driver_settings or {}), field))
    seen = set()
    for layer in payload.overrides:
        key = (layer.office_id, layer.position_id)
        if key in seen:
            raise ValidationError("Cakupan aturan Driver ganda.")
        seen.add(key)
        await validate_scope(db, organization_id, *key)
    kinds = await db.scalars(select(DriverVehicle.details).where(
        DriverVehicle.organization_id == organization_id, DriverVehicle.status == "active"))
    categories = await db.scalars(select(DriverLicense.category).where(DriverLicense.organization_id == organization_id))
    if any(v["kind"] not in payload.accepted_classes for v in kinds) or not set(categories) <= set(payload.categories):
        raise ConflictError("Jenis kendaraan atau kategori pengemudi masih digunakan")
    if payload.signature_clients:
        valid = await db.scalars(select(ClientCompany.id).where(ClientCompany.organization_id == organization_id,
            ClientCompany.status == "active", ClientCompany.id.in_(payload.signature_clients)))
        if set(payload.signature_clients) != set(valid):
            raise ValidationError("Klien tidak tersedia.")
    payload.version += 1
    org.driver_settings = payload.model_dump(mode="json")
    await write_audit(db, ctx, request, organization_id, "settings_updated", "organization",
                      organization_id, version=payload.version, retention_days=payload.retention_days,
                      override_count=len(payload.overrides))
    return payload


@router.put("/vehicles/{vehicle_id}")
async def save_vehicle(organization_id: UUID, vehicle_id: UUID, payload: Vehicle, request: Request,
                       ctx=Depends(admin), db=Depends(get_db)):
    org = await db.get(Organization, organization_id, with_for_update=True, populate_existing=True)
    if org.driver_outsourcing:
        raise ForbiddenError("Kendaraan dikelola klien.")
    rules = Rules.model_validate(org.driver_settings or {})
    if payload.status == "active" and payload.kind not in rules.accepted_classes:
        raise ValidationError("Atur golongan SIM untuk jenis kendaraan ini terlebih dahulu")
    if payload.office_id:
        office = await db.get(Office, payload.office_id)
        if not office or office.organization_id != organization_id or office.deleted_at or office.status != "active":
            raise ValidationError("Lokasi tidak tersedia")
    if payload.client_id:
        client = await db.get(ClientCompany, payload.client_id)
        if not client or client.organization_id != organization_id or client.status != "active":
            raise ValidationError("Klien tidak tersedia")
    v = await db.scalar(select(DriverVehicle).where(DriverVehicle.id == vehicle_id,
                        DriverVehicle.organization_id == organization_id).with_for_update())
    check_version(payload.version, v.version if v else 0)
    previous = v.status if v else None
    if not v:
        v = DriverVehicle(id=vehicle_id, organization_id=organization_id)
        db.add(v)
    elif v.plate != payload.plate:
        raise ValidationError("Nomor polisi kendaraan terdaftar tidak dapat diganti")
    v.plate, v.status, v.version = payload.plate, payload.status, payload.version + 1
    v.client_id, v.office_id = payload.client_id, payload.office_id
    v.details = payload.model_dump(exclude={"plate", "status", "version", "client_id", "office_id", "photo"})
    if payload.photo:
        if previous is not None:
            await db.refresh(v, ["photo"])
            if v.photo:
                db.add(DriverDocumentArchive(organization_id=organization_id, kind="vehicle",
                    subject_id=vehicle_id, version=payload.version, document=v.photo))
        v.photo = seal(payload.photo, f"vehicle:{organization_id}:{vehicle_id}")
    try:
        await db.flush()
    except IntegrityError:
        raise ConflictError("Nomor polisi atau ID kendaraan sudah terdaftar") from None
    await write_audit(db, ctx, request, organization_id, "vehicle_saved", "driver_vehicle",
                      vehicle_id, previous_status=previous, status=v.status, version=v.version)
    return {"id": vehicle_id, "version": payload.version + 1}


@router.put("/licenses/{employee_id}")
async def save_license(organization_id: UUID, employee_id: UUID, payload: License, request: Request,
                       ctx=Depends(admin), db=Depends(get_db)):
    org = await db.get(Organization, organization_id, with_for_update=True, populate_existing=True)
    if payload.category not in Rules.model_validate(org.driver_settings or {}).categories:
        raise ValidationError("Kategori pengemudi tidak tersedia")
    emp = await db.scalar(select(Employee).where(Employee.id == employee_id,
        Employee.organization_id == organization_id, Employee.service_line == "driver",
        Employee.deleted_at.is_(None), Employee.status == "active", Employee.employment_status != "terminated"))
    if not emp:
        raise NotFoundError("Pengemudi tidak ditemukan")
    row = await db.get(DriverLicense, employee_id)
    if row and row.organization_id != organization_id:
        raise NotFoundError("Pengemudi tidak ditemukan")
    check_version(payload.version, row.version if row else 0)
    if row and await db.scalar(select(DriverLicense.employee_id).where(DriverLicense.employee_id == employee_id,
            DriverLicense.renewal.is_not(None))):
        raise ConflictError("Selesaikan pengajuan pembaruan SIM terlebih dahulu.")
    if not row:
        row = DriverLicense(employee_id=employee_id, organization_id=organization_id)
        db.add(row)
    else:
        await db.refresh(row, ["document"])
        db.add(DriverDocumentArchive(organization_id=organization_id, kind="license",
            subject_id=employee_id, version=row.version, document=row.document))
    row.category, row.license_class = payload.category, payload.license_class
    row.expires_on, row.version = payload.expires_on, payload.version + 1
    row.document = seal(payload.photo, f"license:{organization_id}:{employee_id}", payload.number)
    await write_audit(db, ctx, request, organization_id, "license_saved", "driver_license",
                      employee_id, version=row.version)
    return {"version": payload.version + 1}


@router.get("/documents/{kind}/{key}")
async def document(organization_id: UUID, kind: Literal["license", "vehicle"], key: UUID,
                   request: Request, version: int | None = None, ctx=Depends(admin), db=Depends(get_db)):
    model, column = ((DriverLicense, DriverLicense.document) if kind == "license"
                     else (DriverVehicle, DriverVehicle.photo))
    row = await db.get(model, key, options=[undefer(column)])
    if not row or row.organization_id != organization_id:
        raise NotFoundError("Dokumen tidak ditemukan")
    blob = getattr(row, column.key)
    if version is not None and version != row.version:
        blob = await db.scalar(select(DriverDocumentArchive.document).where(
            DriverDocumentArchive.organization_id == organization_id, DriverDocumentArchive.kind == kind,
            DriverDocumentArchive.subject_id == key, DriverDocumentArchive.version == version))
    if not blob:
        raise NotFoundError("Dokumen tidak ditemukan")
    result = unseal(blob, f"{kind}:{organization_id}:{key}")
    await write_audit(db, ctx, request, organization_id, "document_viewed", f"driver_{kind}", key,
                      version=version if version is not None else row.version)
    return JSONResponse(result, headers={"Cache-Control": "private, no-store"})


@router.post("/temporary-vehicles", status_code=201)
async def temporary_vehicle(organization_id: UUID, payload: Identification, request: Request,
                            ctx=Depends(get_tenant_context), db=Depends(get_db)):
    employee = await require_self_employee(db, ctx)
    if (employee.organization_id != organization_id or employee.service_line != "driver"
            or employee.user_id != ctx.user.id or ctx.is_client_viewer):
        raise ForbiddenError("Hanya pengemudi di organisasi ini yang dapat mengajukan kendaraan")
    org = await require_enabled(db, organization_id)
    if org.driver_outsourcing:
        raise ForbiddenError("Kendaraan dikelola klien.")
    from app.attendance.repositories import get_open_record, primary_office_id
    record = await get_open_record(db, org.id, employee.id, on_date=datetime.now(ZoneInfo(org.timezone)).date())
    office_id = record.office_id if record else await primary_office_id(db, employee.id)
    if not scoped_settings(org.driver_settings, office_id, employee.position_id).get("temporary"):
        raise ForbiddenError("Kendaraan sementara tidak diizinkan")
    details = {"model": payload.model}
    if record:
        details.update(requested_for=str(record.id), employee=str(employee.id))
    vehicle = await db.scalar(select(DriverVehicle).where(DriverVehicle.organization_id == organization_id,
        DriverVehicle.plate == payload.plate).with_for_update())
    if vehicle:
        from app.models.entities import AttendanceRecord
        previous = vehicle.details.get("requested_for")
        if (vehicle.status != "temporary" or not record or not previous or
                await db.scalar(select(AttendanceRecord.id).where(AttendanceRecord.id == UUID(previous),
                AttendanceRecord.actual_check_out.is_(None)))):
            raise ConflictError("Nomor polisi sudah terdaftar")
        vehicle.details = details
        vehicle.version += 1
    else:
        vehicle = DriverVehicle(organization_id=organization_id, plate=payload.plate, status="temporary", details=details)
    vehicle.office_id = office_id
    client = (record.policy_snapshot or {}).get("driver_client") if record else None
    vehicle.client_id = UUID(client) if client else None
    db.add(vehicle)
    try:
        await db.flush()
    except IntegrityError:
        raise ConflictError("Nomor polisi sudah terdaftar") from None
    key = vehicle.id
    await write_audit(db, ctx, request, organization_id, "temporary_vehicle_submitted", "driver_vehicle",
                      key, status="temporary")
    return {"id": key, "status": "temporary"}


def eligibility(license_row, vehicle, rules, today, attendance_id=None):
    if vehicle.status != "active" and not (vehicle.status == "temporary" and attendance_id
            and vehicle.details.get("approved_for") == str(attendance_id)):
        return "Kendaraan belum aktif"
    if license_row is None:
        return "SIM belum tercatat"
    if license_row.expires_on < today:
        return "SIM kedaluwarsa"
    if license_row.license_class not in rules.accepted_classes.get(vehicle.details["kind"], ()):
        return "Golongan SIM tidak sesuai"
    return None


@router.get("/eligibility/{employee_id}/{vehicle_id}")
async def check_eligibility(organization_id: UUID, employee_id: UUID, vehicle_id: UUID,
                            ctx=Depends(admin), db=Depends(get_db)):
    org = await db.get(Organization, organization_id)
    if org.driver_outsourcing:
        raise ForbiddenError("Kendaraan dikelola klien.")
    vehicle = await db.get(DriverVehicle, vehicle_id)
    employee = await db.get(Employee, employee_id)
    if (not vehicle or vehicle.organization_id != organization_id or not employee
            or employee.organization_id != organization_id or employee.service_line != "driver"
            or employee.deleted_at or employee.status != "active" or employee.employment_status != "active"):
        raise NotFoundError("Pengemudi atau kendaraan tidak tersedia")
    row = await db.scalar(select(DriverLicense).where(
        DriverLicense.organization_id == organization_id, DriverLicense.employee_id == employee_id))
    today = datetime.now(ZoneInfo(org.timezone)).date()
    reason = eligibility(row, vehicle, Rules.model_validate(org.driver_settings or {}), today)
    from app.driver.placements import placements
    try:
        offices, allowed = await placements(db, org, employee.id, today)
        if (vehicle.office_id and vehicle.office_id not in offices or
                vehicle.client_id not in ({c.client_company_id for c, _ in allowed.values()} if allowed else {None})):
            reason = "Kendaraan di luar penempatan."
    except ConflictError as error:
        reason = error.detail
    return {"eligible": reason is None, "reason": reason}
