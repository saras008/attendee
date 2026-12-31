"""Only persisted, uniquely attributable evidence can enter a backup."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, model_validator
from sqlalchemy import and_, or_, select

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import CleaningActivity as Activity
from app.models.entities import (
    CleaningArea,
    ClientCompany,
    Employee,
    GuardCheckpoint,
    Office,
    Organization,
)
from app.models.entities import CleaningAreaAssignment as Assignment
from app.models.entities import PatrolRouteAssignment as Route
from app.models.entities import PatrolScan as Scan
from app.phase6.photos.scope import A, Contract, Evidence, R, now, resolve
from app.phase6.report_modes import report_permissions
from app.services.media_object_keys import key_prefix
from app.services.media_retention import operational_photo_policies

cfg = get_settings()
Category = Literal["attendance", "patrol", "cleaning", "issue"]


class Selection(BaseModel):
    organization: UUID
    client: UUID
    office: UUID | None = None
    start: date
    end: date
    categories: list[Category]

    @model_validator(mode="after")
    def valid(self):
        if not 0 <= (self.end - self.start).days < cfg.backup_days:
            raise ValueError(f"Pilih 1–{cfg.backup_days} hari")
        self.categories = sorted(set(self.categories))
        if not self.categories:
            raise ValueError("Pilih kategori foto")
        return self


def allowed(ctx, org, office):
    return (
        ctx.user.is_active
        and not ctx.user.deleted_at
        and report_permissions(ctx)["reports.photo_backup"]
        and (
            ctx.is_super_admin
            or any(
                g.name == "hr_admin" and g.organization_id == org and g.office_id in (None, office)
                for g in ctx.grants
            )
        )
    )


async def choices(db, ctx, org=None):
    if not report_permissions(ctx)["reports.photo_backup"]:
        raise ForbiddenError("Izin backup diperlukan")
    stmt = (
        select(Organization, ClientCompany, Office)
        .select_from(Contract)
        .join(Organization, Organization.id == Contract.organization_id)
        .join(
            ClientCompany,
            and_(
                ClientCompany.id == Contract.client_company_id,
                ClientCompany.organization_id == Organization.id,
            ),
        )
        .join(
            Office, and_(Office.id == Contract.office_id, Office.organization_id == Organization.id)
        )
        .where(
            Organization.deleted_at.is_(None),
            Organization.status == "active",
            Office.deleted_at.is_(None),
            ClientCompany.status == "active",
            Contract.status == "active",
        )
    )
    if org:
        stmt = stmt.where(Organization.id == org)
    if not ctx.is_super_admin:
        stmt = stmt.where(
            Organization.id.in_([g.organization_id for g in ctx.grants if g.name == "hr_admin"])
        )
    return [
        (o, c, s)
        for o, c, s in (
            await db.execute(stmt.order_by(Organization.name, ClientCompany.name, Office.name))
        ).unique()
        if allowed(ctx, o.id, s.id)
    ]


async def records(db, q, s):
    org = q.organization
    zone = local_zone(s.timezone)
    if "attendance" in q.categories:
        stmt = (
            select(Evidence, A, R, Employee.full_name)
            .select_from(Evidence)
            .join(A, A.id == Evidence.attendance_record_id)
            .join(Employee, Employee.id == A.employee_id)
            .outerjoin(
                R,
                and_(
                    R.organization_id == org,
                    R.office_id == s.id,
                    R.employee_id == A.employee_id,
                    or_(
                        R.id == A.roster_assignment_id,
                        and_(A.roster_assignment_id.is_(None), R.attendance_record_id == A.id),
                    ),
                ),
            )
            .where(
                A.organization_id == org,
                A.office_id == s.id,
                Employee.organization_id == org,
                Evidence.organization_id == org,
                Evidence.employee_id == A.employee_id,
                Evidence.storage_backend == "s3",
                or_(
                    R.duty_date.between(q.start, q.end),
                    and_(R.id.is_(None), A.attendance_date.between(q.start, q.end)),
                ),
            )
        )
        async for e, a, r, name in await db.stream(stmt.execution_options(yield_per=200)):
            origin = (a.policy_snapshot or {}).get("driver_contract")
            line = (
                r.service_line if r else a.service_line_at_entry or ("driver" if origin else None)
            )
            if (
                a.assignment_review_required
                or (a.roster_assignment_id and not r)
                or a.service_line_at_entry not in (None, line)
                or (
                    r
                    and r.status
                    not in ("assigned", "checked_in", "checked_out", "completed", "missed")
                )
            ):
                line = None
            expires = min(
                e.retention_expires_at or e.server_received_at,
                e.server_received_at + timedelta(days=61),
            )
            yield (
                line,
                origin,
                r.duty_date if r else a.attendance_date,
                e.captured_at,
                name,
                e.id,
                "attendance",
                "MASUK" if e.artifact_type == "clock_in_selfie" else "PULANG",
                e.storage_key,
                e.storage_profile_id,
                e.byte_size,
                e.sha256,
                expires,
            )
    policies = operational_photo_policies()
    if "patrol" in q.categories:
        start = datetime.combine(q.start, datetime.min.time(), zone)
        end = datetime.combine(q.end, datetime.max.time(), zone)
        stmt = (
            select(Scan, Route.duty_date, Employee.full_name, GuardCheckpoint.name)
            .select_from(Scan)
            .join(Employee, Employee.id == Scan.employee_id)
            .join(GuardCheckpoint, GuardCheckpoint.id == Scan.checkpoint_id)
            .outerjoin(
                Route,
                and_(
                    Route.id == Scan.route_assignment_id,
                    Route.organization_id == org,
                    Route.office_id == s.id,
                ),
            )
            .where(
                Scan.organization_id == org,
                Scan.office_id == s.id,
                Employee.organization_id == org,
                GuardCheckpoint.organization_id == org,
                GuardCheckpoint.office_id == s.id,
                Scan.photo_storage_backend == "s3",
                or_(
                    Route.duty_date.between(q.start, q.end),
                    and_(Scan.route_assignment_id.is_(None), Scan.scanned_at.between(start, end)),
                ),
            )
        )
        async for p, day, name, pos in await db.stream(stmt.execution_options(yield_per=200)):
            days = policies["patrol"]
            yield (
                "security",
                None,
                day,
                p.scanned_at,
                name,
                p.id,
                "patrol",
                pos,
                p.photo_storage_key,
                p.photo_storage_profile_id,
                p.photo_byte_size,
                p.photo_sha256,
                p.photo_expired_at
                or (p.scanned_at + timedelta(days=days) if days is not None else None),
            )
    if {"cleaning", "issue"}.intersection(q.categories):
        stmt = (
            select(Activity, R.duty_date, Employee.full_name, CleaningArea.name)
            .select_from(Activity)
            .join(Assignment, Assignment.id == Activity.area_assignment_id)
            .join(R, R.id == Assignment.roster_assignment_id)
            .join(CleaningArea, CleaningArea.id == Assignment.cleaning_area_id)
            .join(Employee, Employee.user_id == Activity.actor_user_id)
            .where(
                Activity.organization_id == org,
                Assignment.organization_id == org,
                Assignment.office_id == s.id,
                R.organization_id == org,
                R.office_id == s.id,
                R.service_line == "cleaning",
                R.duty_date.between(q.start, q.end),
                CleaningArea.organization_id == org,
                CleaningArea.office_id == s.id,
                Employee.organization_id == org,
                Activity.activity_type.in_(("checklist", "photo", "issue")),
            )
        )
        async for a, day, name, area in await db.stream(stmt.execution_options(yield_per=200)):
            cat = "issue" if a.activity_type == "issue" else "cleaning"
            m = a.payload.get("photo") or {}
            if cat not in q.categories or m.get("backend") != "s3":
                continue
            stamp = a.payload.get("photo_captured_at")
            captured = datetime.fromisoformat(stamp) if stamp else a.created_at
            days = policies[cat]
            yield (
                "cleaning",
                None,
                day,
                captured,
                name,
                a.id,
                cat,
                area + "_" + (a.payload.get("photo_phase") or cat).upper(),
                m.get("storage_key"),
                m.get("storage_profile_id"),
                m.get("byte_size"),
                m.get("sha256"),
                a.created_at
                if m.get("expired_at")
                else a.created_at + timedelta(days=days)
                if days is not None
                else None,
            )


async def prepare(db, ctx, q):
    sites = [
        (c, s)
        for _, c, s in await choices(db, ctx, q.organization)
        if c.id == q.client and (not q.office or q.office == s.id)
    ]
    if not sites:
        raise ForbiddenError("Cakupan backup ditolak")
    rows = {}
    ambiguous = False
    expired = 0
    stats = {k: {"count": 0, "size": 0} for k in q.categories}
    stamp = now()
    total_bytes = 0
    for client, s in sites:
        contracts = list(
            await db.scalars(
                select(Contract).where(
                    Contract.organization_id == q.organization,
                    Contract.office_id == s.id,
                    Contract.start_date <= q.end,
                    or_(Contract.end_date.is_(None), Contract.end_date >= q.start),
                )
            )
        )
        async for (
            line,
            origin,
            duty,
            captured,
            name,
            eid,
            cat,
            label,
            key,
            profile,
            size,
            sha,
            expires,
        ) in records(db, q, s):
            local = (captured if captured.tzinfo else captured.replace(tzinfo=UTC)).astimezone(
                local_zone(s.timezone)
            )
            day = duty or local.date()
            contract = resolve(contracts, line, day, origin)
            if not contract:
                ambiguous = True
                continue
            if contract.client_company_id != q.client or contract.status != "active":
                continue
            if expires and expires <= stamp:
                expired += 1
                continue
            if (
                not key
                or key.startswith(("backups/", "reports/"))
                or (key.startswith("v2/") and not key.startswith(key_prefix(q.organization, cat)))
            ):
                ambiguous = True
                continue
            row = {
                "id": str(eid),
                "client": client.name,
                "site": s.name,
                "site_id": str(s.id),
                "contract": str(contract.id),
                "day": str(day),
                "fallback": not duty,
                "captured": local.isoformat(),
                "employee": name,
                "category": cat,
                "label": label,
                "key": key,
                "profile": str(profile) if profile else None,
                "size": size or 0,
                "sha": sha,
                "expires": expires.isoformat() if expires else None,
            }
            if (cat, str(eid)) in rows:
                continue
            total_bytes += row["size"]
            if total_bytes > cfg.backup_total_bytes:
                raise ValidationError(
                    "Ukuran melebihi batas. Persempit periode, lokasi atau kategori."
                )
            rows[cat, str(eid)] = row
    items = [rows[k] for k in sorted(rows)]
    for r in items:
        stats[r["category"]]["count"] += 1
        stats[r["category"]]["size"] += r["size"]
    summary = {
        "client": sites[0][0].name,
        "site": sites[0][1].name if q.office else "Semua Lokasi",
        "stats": stats,
        "count": len(items),
        "size": total_bytes,
        "expired": expired,
        "ambiguous": ambiguous,
        "part_bytes": cfg.backup_part_bytes,
    }
    digest = hashlib.sha256(
        json.dumps([q.model_dump(mode="json"), summary, items], sort_keys=True).encode()
    ).hexdigest()
    return items, summary, digest
