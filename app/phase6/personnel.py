"""Operational personnel reports reuse Rekap's assignment and attendance calculations."""
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.exceptions import ForbiddenError, ValidationError
from app.core.timezones import local_today
from app.models.entities import Employee, EmployeeOffice, Office, Organization, Position
from app.phase6 import report_modes, services


class Selection(BaseModel):
    organization_id: UUID | None = None
    office_id: UUID | None = None
    employee_ids: list[UUID] | None = Field(default=None, min_length=1)
    date_from: date
    date_to: date
    kind: Literal["pdf", "xlsx", "csv"]
    signatures: bool = False

    def days(self):
        days = (self.date_to - self.date_from).days + 1
        if not 1 <= days <= 366 or self.date_to > local_today():
            raise ValidationError("Pilih 1–366 hari hingga hari ini")
        return days


def authorize(ctx):
    rights = report_modes.report_permissions(ctx)
    if not (rights["reports.personal_detail"] and rights["reports.export"]):
        raise ForbiddenError("Ekspor per personel tidak diizinkan")


async def locations(db, ctx, organization_id, office_id):
    authorize(ctx)
    stmt = select(Office.id, Office.organization_id).where(Office.deleted_at.is_(None))
    if organization_id:
        if not ctx.can_access_organization(organization_id):
            raise ForbiddenError("Organisasi di luar cakupan")
        stmt = stmt.where(Office.organization_id == organization_id)
    if office_id:
        stmt = stmt.where(Office.id == office_id)
    if not ctx.is_super_admin:
        stmt = stmt.where(Office.organization_id.in_(ctx.organization_ids))
    sites = {site for site, org in await db.execute(stmt) if ctx.can_access_office(org, site)}
    if office_id and not sites:
        raise ForbiddenError("Lokasi di luar cakupan")
    return sites


async def directory(db, ctx, sites, ids=None):
    stmt = (select(Employee.id, Employee.full_name.label("name"), Employee.employee_number.label("number"),
                   Organization.name.label("organization"), Organization.id.label("org"),
                   Position.name.label("position"))
            .select_from(Employee).join(Organization, Organization.id == Employee.organization_id)
            .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
            .join(Office, Office.id == EmployeeOffice.office_id)
            .outerjoin(Position, (Position.id == Employee.position_id) &
                       (Position.organization_id == Employee.organization_id))
            .where(Employee.id.in_(services.report_employee_ids(ctx)),
                   EmployeeOffice.organization_id == Employee.organization_id,
                   Office.organization_id == Employee.organization_id, Office.id.in_(sites))
            .distinct().order_by(Employee.full_name, Employee.id))
    if ids is not None:
        stmt = stmt.where(Employee.id.in_(ids))
    people = {r.id: dict(r._mapping) for r in await db.execute(stmt)}
    if ids is not None and set(ids) != people.keys():
        raise ForbiddenError("Cakupan personel telah berubah")
    return people


async def restore(db, ctx, job):
    opts = job.personnel_options
    selection = Selection.model_validate(opts["selection"])
    sites = {UUID(s) for s in opts["sites"]}
    if not sites <= await locations(db, ctx, selection.organization_id, selection.office_id):
        raise ForbiddenError("Cakupan lokasi telah berubah")
    await db.refresh(job, ["employee_scope"])
    people = await directory(db, ctx, sites, [UUID(i) for i in job.employee_scope])
    if not people:
        raise ForbiddenError("Personel tidak tersedia")
    return selection, sites, people


async def collect(db, ctx, selection, sites, people, *, preview=False):
    result = []
    ids = list(people)
    batch_size = min(1000, 30000 // selection.days())
    for offset in range(0, len(ids), batch_size):
        batch = ids[offset:offset+batch_size]
        data = await services.report_payload(
            db, ctx, date_from=selection.date_from, date_to=selection.date_to,
            group_by="day", include_detail=True, organization_id=selection.organization_id,
            office_id=selection.office_id, selected_people=set(batch), selected_sites=sites)
        detail = data["detail"]
        indexed = {p["id"]: p for p in detail["people"]}
        for key in batch:
            person = indexed.get(str(key), {})
            rows = []
            for day in (() if preview else detail["days"]):
                cells = person.get("cells", {}).get(day, [])
                if cells:
                    rows.extend(detail["entries"][i] for i in cells)
                else:
                    rows.append({"date": day, "code": "-"})
            result.append(dict(people[key], rows=rows, rate=person.get("rate"),
                               **{k: person.get(k, 0) for k in ("expected", "present", "late", "absent")}))
    return result
