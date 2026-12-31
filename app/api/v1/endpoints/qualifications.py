from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.v1.endpoints.employment import authorized
from app.api.v1.endpoints.placements import Context, Database
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import (
    EmployeeQualification,
    Office,
    Organization,
    QualificationRule,
    RosterPost,
    utcnow,
)
from app.services import qualifications as service
from app.services.audit_service import log_audit

router = APIRouter(prefix="/employees/{employee_id}/qualifications", tags=["Employees"])
Code = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=60,
        to_upper=True,
        pattern=r"^[A-Za-z][A-Za-z0-9_-]+$",
    ),
]


class Evidence(BaseModel, extra="forbid"):
    code: Code
    valid_from: date
    expires_on: date | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.code == "SIM":
            raise ValueError("Gunakan Administrasi Driver untuk SIM")
        if self.expires_on and self.expires_on < self.valid_from:
            raise ValueError("Periode terbalik")
        return self


class Requirement(BaseModel, extra="forbid"):
    code: Code
    mandatory: bool = Field(strict=True)
    office_id: UUID | None = None
    post_id: UUID | None = None
    reminders: list[Annotated[int, Field(strict=True, ge=1, le=365)]] = Field(
        default_factory=lambda: list(service.DEFAULT_DAYS), min_length=1, max_length=12
    )


async def save(db, ctx, person, item, action):
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Persyaratan sudah tercatat untuk lingkup ini") from exc
    detail = {"code": item.code, "service": person.service_line}
    if isinstance(item, QualificationRule):
        detail.update(
            mandatory=item.mandatory,
            office=str(item.office_id),
            post=str(item.post_id),
            reminders=item.reminders,
        )
    else:
        detail.update(
            employee_id=str(person.id),
            valid_from=str(item.valid_from),
            expires_on=str(item.expires_on),
        )
    await log_audit(
        db,
        ctx,
        organization_id=person.organization_id,
        action="employee.qualification_" + action,
        resource_type="qualification",
        resource_id=item.id,
        after=detail,
    )
    await db.commit()
    return {"id": item.id}


@router.get("")
async def summary(employee_id: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    org = await db.get(Organization, person.organization_id)
    day = utcnow().astimezone(local_zone(org.timezone)).date()
    docs = await service.credentials(db, org.id, person.id)
    rules = list(
        await db.scalars(
            service.rules(org.id, person.service_line).order_by(QualificationRule.code)
        )
    )
    offices = dict(
        (
            await db.execute(
                select(Office.id, Office.name)
                .where(
                    Office.organization_id == org.id,
                    Office.deleted_at.is_(None),
                    Office.status == "active",
                )
                .order_by(Office.name)
            )
        ).all()
    )
    posts = list(
        await db.execute(
            select(RosterPost.id, RosterPost.name, RosterPost.office_id)
            .where(
                RosterPost.organization_id == org.id,
                RosterPost.service_line == person.service_line,
                RosterPost.status == "active",
                RosterPost.office_id.in_(offices.keys()),
            )
            .order_by(RosterPost.name)
        )
    )
    active = {d["code"] for d in docs if service.valid(d, day)}
    offsets = {}
    for rule in rules:
        offsets.setdefault(rule.code, set()).update(rule.reminders)
    return {
        "day": day,
        "service": person.service_line,
        "documents": [
            service.describe(d, day, offsets.get(d["code"], service.DEFAULT_DAYS)) for d in docs
        ],
        "rules": [
            {
                "id": r.id,
                "code": r.code,
                "mandatory": r.mandatory,
                "office_id": r.office_id,
                "post_id": r.post_id,
                "reminders": r.reminders,
                "met": r.code in active,
            }
            for r in rules
        ],
        "offices": [{"id": k, "name": v} for k, v in offices.items()],
        "posts": [dict(p._mapping) for p in posts],
    }


@router.post("")
async def record(employee_id: UUID, body: Evidence, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    if person.user_id == ctx.user.id:
        raise ForbiddenError("Tidak boleh memverifikasi dokumen sendiri")
    existing = await db.scalar(
        select(EmployeeQualification.id).where(
            EmployeeQualification.organization_id == person.organization_id,
            EmployeeQualification.employee_id == person.id,
            EmployeeQualification.code == body.code,
            EmployeeQualification.revoked_at.is_(None),
            (EmployeeQualification.expires_on.is_(None))
            | (EmployeeQualification.expires_on >= body.valid_from),
            EmployeeQualification.valid_from <= (body.expires_on or date.max),
        )
    )
    if existing:
        raise ConflictError("Periode kompetensi bertumpuk")
    item = EmployeeQualification(
        organization_id=person.organization_id, employee_id=person.id, **body.model_dump()
    )
    db.add(item)
    return await save(db, ctx, person, item, "recorded")


@router.delete("/documents/{key}")
async def revoke(employee_id: UUID, key: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    if person.user_id == ctx.user.id:
        raise ForbiddenError("Tidak boleh mengubah dokumen sendiri")
    item = await db.scalar(
        select(EmployeeQualification)
        .where(
            EmployeeQualification.id == key,
            EmployeeQualification.organization_id == person.organization_id,
            EmployeeQualification.employee_id == person.id,
            EmployeeQualification.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if not item:
        raise NotFoundError("Dokumen tidak tersedia")
    item.revoked_at = utcnow()
    return await save(db, ctx, person, item, "revoked")


@router.post("/rules")
async def add_rule(employee_id: UUID, body: Requirement, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    org = person.organization_id
    if body.office_id and not await db.scalar(
        select(Office.id).where(
            Office.organization_id == org,
            Office.id == body.office_id,
            Office.status == "active",
            Office.deleted_at.is_(None),
        )
    ):
        raise ValidationError("Lokasi tidak tersedia")
    if body.post_id and not await db.scalar(
        select(RosterPost.id).where(
            RosterPost.organization_id == org,
            RosterPost.office_id == body.office_id,
            RosterPost.id == body.post_id,
            RosterPost.service_line == person.service_line,
            RosterPost.status == "active",
        )
    ):
        raise ValidationError("Pos tidak sesuai layanan atau lokasi")
    item = QualificationRule(
        organization_id=org, service_line=person.service_line, **body.model_dump()
    )
    item.reminders = sorted(set(body.reminders), reverse=True)
    db.add(item)
    return await save(db, ctx, person, item, "required")


@router.delete("/rules/{key}")
async def remove_rule(employee_id: UUID, key: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    item = await db.scalar(
        service.rules(person.organization_id, person.service_line)
        .where(QualificationRule.id == key)
        .with_for_update()
    )
    if not item:
        raise NotFoundError("Persyaratan tidak tersedia")
    await db.delete(item)
    return await save(db, ctx, person, item, "removed")


@router.get("/reminders")
async def reminders(employee_id: UUID, ctx: Context, db: Database):
    person = await authorized(db, ctx, employee_id)
    org = await db.get(Organization, person.organization_id)
    day = utcnow().astimezone(local_zone(org.timezone)).date()
    return await service.reminders(db, org.id, person.service_line, day)
