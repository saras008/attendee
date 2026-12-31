"""Resolve contract attribution before projecting any evidence."""

import hashlib
import json
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import AttendanceEvidenceArtifact as Evidence
from app.models.entities import AttendanceRecord as A
from app.models.entities import ClientCompany, Employee, Office, Organization
from app.models.entities import ClientServiceContract as Contract
from app.models.entities import ReportEdition as Edition
from app.models.entities import RosterAssignment as R
from app.phase6.report_modes import report_permissions


def now():
    return datetime.now(UTC)


class Selection(BaseModel):
    office: UUID
    client: UUID
    service: Literal["security", "cleaning", "driver", "manpower", "all"]
    start: date
    end: date
    final: bool = False

    @model_validator(mode="after")
    def period(self):
        if not (
            (self.start.weekday() == 0 and self.end == self.start + timedelta(days=6))
            or (
                self.start.day == 1
                and self.end
                == self.start.replace(day=monthrange(self.start.year, self.start.month)[1])
            )
        ):
            raise ValueError("Gunakan Senin–Minggu atau satu bulan kalender")
        return self


def rights(ctx, site):
    if (
        not site
        or site.deleted_at
        or not ctx.user.is_active
        or ctx.user.deleted_at
        or not report_permissions(ctx)["reports.photo_export"]
    ):
        raise ForbiddenError("Akses berfoto ditolak")
    roles = {
        g.name
        for g in ctx.grants
        if g.organization_id == site.organization_id
        and (
            g.office_id == site.id
            or g.office_id is None
            and (g.name == "hr_admin" or site.id in ctx.employee_office_ids)
        )
    }
    manage = ctx.is_super_admin or "hr_admin" in roles
    final = manage or bool(roles & {"office_admin", "bujp_admin"})
    if not final and not ("supervisor" in roles and ctx.employee_id):
        raise ForbiddenError("Tidak memiliki izin ekspor berfoto")
    return manage, final


async def contracts(db, site):
    return list(
        await db.scalars(
            select(Contract)
            .where(
                Contract.organization_id == site.organization_id,
                Contract.office_id == site.id,
                Contract.status == "active",
            )
            .order_by(Contract.id)
        )
    )


def resolve(cs, line, day, origin):
    matches = [
        c
        for c in cs
        if c.service_line == line
        and c.start_date <= day
        and (not c.end_date or c.end_date >= day)
        and (not origin or str(c.id) == origin)
    ]
    return matches[0] if len(matches) == 1 else None


async def freeze(db, site, start, end):
    cs = await contracts(db, site)
    if not any(c.photo_export for c in cs):
        return []
    org = site.organization_id
    stmt = (
        select(R, A, Employee)
        .join(Employee, Employee.id == R.employee_id)
        .outerjoin(
            A,
            (A.organization_id == org)
            & (A.office_id == site.id)
            & (A.employee_id == R.employee_id)
            & (
                (A.roster_assignment_id == R.id)
                | ((A.roster_assignment_id.is_(None)) & (A.id == R.attendance_record_id))
            ),
        )
        .where(
            R.organization_id == org,
            R.office_id == site.id,
            Employee.organization_id == org,
            R.duty_date.between(start, end),
            R.status.in_(("assigned", "checked_in", "checked_out", "completed", "missed")),
        )
        .order_by(R.service_line, R.employee_id, R.planned_start, R.id)
    )
    rows = []
    for r, a, e in await db.execute(stmt):
        origin = (a.policy_snapshot or {}).get("driver_contract") if a else None
        if a and (
            a.assignment_review_required or a.service_line_at_entry not in (None, r.service_line)
        ):
            continue
        c = resolve(cs, r.service_line, r.duty_date, origin)
        if not c or not c.photo_export:
            continue
        rows.append(
            {
                "person": str(e.id),
                "name": e.full_name,
                "line": r.service_line,
                "day": str(r.duty_date),
                "duty": str(r.id),
                "contract": str(c.id),
                "record": str(a.id) if a else None,
                "status": a.attendance_status if a else r.status,
                "times": [
                    t.isoformat() if t else None for t in (a.actual_check_in, a.actual_check_out)
                ]
                if a
                else [None, None],
            }
        )
    # Order-based Driver attendance can have a contract snapshot without a roster.
    seen = {r["record"] for r in rows}
    for a, e in await db.execute(
        select(A, Employee)
        .join(Employee, Employee.id == A.employee_id)
        .where(
            A.organization_id == org,
            A.office_id == site.id,
            Employee.organization_id == org,
            A.attendance_date.between(start, end),
            A.assignment_review_required.is_(False),
            A.roster_assignment_id.is_(None),
            A.policy_snapshot["driver_contract"].as_string().is_not(None),
        )
        .order_by(A.employee_id, A.attendance_date, A.id)
    ):
        origin = a.policy_snapshot["driver_contract"]
        c = resolve(cs, "driver", a.attendance_date, origin) if origin else None
        if (
            str(a.id) in seen
            or not c
            or not c.photo_export
            or a.service_line_at_entry not in (None, "driver")
        ):
            continue
        rows.append(
            {
                "person": str(e.id),
                "name": e.full_name,
                "line": "driver",
                "day": str(a.attendance_date),
                "duty": str(a.id),
                "contract": str(c.id),
                "record": str(a.id),
                "status": a.attendance_status,
                "times": [
                    t.isoformat() if t else None for t in (a.actual_check_in, a.actual_check_out)
                ],
            }
        )
    return sorted(rows, key=lambda r: (r["line"], r["person"], r["day"]))


async def prepare(db, ctx, q):
    site = await db.get(Office, q.office)
    _, full = rights(ctx, site)
    org = await db.get(Organization, site.organization_id)
    client = await db.get(ClientCompany, q.client)
    if (
        not org
        or org.deleted_at
        or org.status != "active"
        or not client
        or client.organization_id != org.id
        or client.status != "active"
        or q.final
        and not full
    ):
        raise ForbiddenError("Cakupan ditolak")
    cs = [
        c
        for c in await contracts(db, site)
        if c.client_company_id == q.client
        and q.service in ("all", c.service_line)
        and c.start_date <= q.end
        and (not c.end_date or c.end_date >= q.start)
    ]
    allowed = {str(c.id): c for c in cs if c.photo_export}
    excluded = [c.service_line for c in cs if not c.photo_export]
    if not allowed:
        raise ForbiddenError("Tidak ada kontrak yang mengizinkan foto")
    doc = None
    if q.final:
        doc = await db.scalar(
            select(Edition)
            .options(undefer(Edition.snapshot))
            .where(
                Edition.office_id == site.id,
                Edition.start == q.start,
                Edition.end == q.end,
                Edition.payroll.is_(False),
            )
            .order_by(Edition.revision.desc())
            .limit(1)
        )
        if not doc or doc.state not in ("locked", "published") or "photo_rows" not in doc.snapshot:
            raise ConflictError("Perlu periode terkunci dengan snapshot berfoto")
        source = doc.snapshot["photo_rows"]
    else:
        source = await freeze(db, site, q.start, q.end)
    rows = [
        dict(r)
        for r in source
        if r["contract"] in allowed
        and allowed[r["contract"]].service_line == r["line"]
        and allowed[r["contract"]].start_date
        <= date.fromisoformat(r["day"])
        <= (allowed[r["contract"]].end_date or date.max)
    ]
    if not full:
        team = set(
            map(
                str,
                await db.scalars(
                    select(Employee.id).where(
                        Employee.organization_id == org.id,
                        Employee.manager_id == ctx.employee_id,
                        Employee.deleted_at.is_(None),
                    )
                ),
            )
        )
        rows = [r for r in rows if r["person"] in team]
    if not rows:
        raise ValidationError("Tidak ada penugasan yang dapat diatribusikan secara unik")
    ids = {UUID(r["record"]) for r in rows if r["record"]}
    evidence = {}
    for a in await db.scalars(
        select(Evidence)
        .where(
            Evidence.organization_id == org.id,
            Evidence.attendance_record_id.in_(ids),
            Evidence.artifact_type.in_(("clock_in_selfie", "clock_out_selfie")),
        )
        .order_by(Evidence.server_received_at, Evidence.id)
    ):
        evidence[str(a.attendance_record_id), str(a.employee_id), a.artifact_type] = a
    stamp = now()
    assets = {}
    for r in rows:
        r["photos"] = []
        r["missing"] = []
        for i, k in enumerate(("clock_in_selfie", "clock_out_selfie")):
            a = evidence.get((r["record"], r["person"], k))
            photo = None
            if a and a.retention_expires_at and r["times"][i]:
                expires = min(a.retention_expires_at, a.server_received_at + timedelta(days=61))
                if expires > stamp:
                    photo = str(a.id)
                    assets[photo] = (a, expires)
            r["photos"].append(photo)
            old = (
                r["times"][i]
                and datetime.fromisoformat(r["times"][i]) + timedelta(days=61) <= stamp
            )
            r["missing"].append(
                "Foto kedaluwarsa" if not photo and (a or old) else "Tidak tersedia"
            )
    meta = dict(
        site=site.name,
        org=org.name,
        address=org.address or "",
        client=client.name,
        zone=site.timezone,
        refs={k: c.contract_reference or k for k, c in allowed.items()},
        excluded=excluded,
        revision=doc.revision if doc else 0,
        edition=str(doc.id) if doc else None,
        **q.model_dump(mode="json", exclude={"client"}),
    )
    logo = (org.photo_policy or {}).get("logo")
    digest = hashlib.sha256(
        json.dumps(
            [
                meta,
                [str(c.updated_at) for c in cs],
                str(q.client),
                rows,
                logo,
                [(k, str(v[1]), v[0].sha256) for k, v in assets.items()],
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return site, doc, meta, rows, assets, digest, logo
