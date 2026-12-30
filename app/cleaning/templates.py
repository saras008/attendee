"""Snapshot and safely apply Cleaning area and checklist templates."""

import hashlib
import json

from sqlalchemy import select

from app.cleaning import service
from app.cleaning.schemas import CleaningAreaCreate
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import CleaningArea, CleaningAreaTemplate, CleaningStandardVersion, Office
from app.permissions.context import HR_ADMIN
from app.services.audit_service import log_audit


async def _managed_site(db, ctx, office_id):
    office = await service._get_office(db, ctx, office_id)
    if not ctx.can_manage_organization(office.organization_id):
        raise ForbiddenError("Pengelolaan template memerlukan akses HR pada organisasi ini.")
    return office


async def _snapshot(db, office):
    rows = list(await db.scalars(select(CleaningArea).where(
        CleaningArea.office_id == office.id, CleaningArea.organization_id == office.organization_id,
    ).order_by(CleaningArea.is_floor.desc(), CleaningArea.code)))
    codes = {row.id: row.code for row in rows if row.status == "active" and row.is_floor}
    return [dict(code=row.code, name=row.name, floor_label=row.floor_label,
                 parent_code=codes.get(row.parent_area_id), is_floor=row.is_floor,
                 instruction=row.instruction, workers_required=row.workers_required,
                 inspection_required=row.inspection_required, is_priority=row.is_priority,
                 checklist_items=row.checklist_items)
            for row in rows if row.status == "active" and (not row.parent_area_id or row.parent_area_id in codes)]


def describe(template):
    return dict(id=template.id, name=template.name, category=template.category, area_count=len(template.items),
                organization_id=template.organization_id, created_at=template.created_at)


async def list_templates(db, ctx, office_id):
    office = await _managed_site(db, ctx, office_id)
    return [describe(item) for item in await db.scalars(select(CleaningAreaTemplate).where(
        CleaningAreaTemplate.organization_id == office.organization_id,
    ).order_by(CleaningAreaTemplate.created_at.desc(), CleaningAreaTemplate.id))]


async def save_template(db, ctx, payload, request):
    ctx.assert_read_only()
    office = await _managed_site(db, ctx, payload.source_office_id)
    items = await _snapshot(db, office)
    if not items or len(items) > 200:
        raise ValidationError("Site sumber harus memiliki 1–200 lantai dan paket aktif.")
    template = CleaningAreaTemplate(organization_id=office.organization_id, name=payload.name,
                                    category=payload.category or None, created_by=ctx.user.id, items=items)
    db.add(template)
    await db.flush()
    db.add(CleaningStandardVersion(template_id=template.id, version=1, created_by=ctx.user.id, items=items))
    await log_audit(db, ctx, action="cleaning.area_template_created", resource_type="cleaning_area_template",
                    resource_id=template.id, organization_id=office.organization_id,
                    after={"source_office_id": str(office.id), "area_count": len(items)}, request=request)
    return describe(template)


def area_conflicts(items, existing):
    """Compare names across sites where automatically generated codes differ."""
    floors = {row.id: row.name for row in existing if row.is_floor}
    names = {(row.name.strip().casefold(), (floors.get(row.parent_area_id) or row.floor_label or "").strip().casefold()): row.code
             for row in existing if not row.is_floor}
    labels = {item["code"]: item["name"] for item in items if item["is_floor"]}
    conflicts = {}
    for item in items:
        if item["is_floor"]:
            continue
        code = item["code"]
        floor = labels.get(item["parent_code"]) or item["floor_label"] or ""
        key = (item["name"].strip().casefold(), floor.strip().casefold())
        if not item["checklist_items"]:
            conflicts[code] = "Checklist area kosong."
        elif names.setdefault(key, code) != code:
            conflicts[code] = "Nama area sudah digunakan di lokasi dan lantai ini."
    return conflicts


def _plan_for_site(items, snapshot, existing):
    conflicts = area_conflicts(items, existing)
    by_code = {row["code"]: row for row in snapshot}
    available_floors = {row.code for row in existing if row.is_floor and row.status == "active"}
    existing_codes = {row.code for row in existing}
    rows = []
    for item in items:
        code = item["code"]
        parent = item["parent_code"]
        if code in existing_codes:
            status = "skip" if by_code.get(code) == item else "review"
            reason = "Sudah ada" if status == "skip" else "Konfigurasi site berbeda. Pertahankan konfigurasi lokal."
        elif code in conflicts:
            status, reason = "review", conflicts[code]
        elif parent and parent not in available_floors:
            status, reason = "review", "Lantai belum tersedia atau kodenya bentrok."
        else:
            status, reason = "add", None
            if item["is_floor"]:
                available_floors.add(code)
        rows.append(dict(code=code, name=item["name"], parent_code=parent, status=status, reason=reason))
    return rows


async def apply_template(db, ctx, payload, request):
    if payload.preview_token:
        ctx.assert_read_only()
    if not (ctx.is_super_admin or HR_ADMIN in ctx.roles):
        raise ForbiddenError("Penerapan template memerlukan akses HR.")
    targets = [await _managed_site(db, ctx, id_) for id_ in sorted(payload.target_office_ids)]
    template = None
    if payload.template_id:
        template = await db.get(CleaningAreaTemplate, payload.template_id)
        if not template or not ctx.can_manage_organization(template.organization_id):
            raise NotFoundError("Template tidak ditemukan.")
        source_org = template.organization_id
        items = template.items
    else:
        source = await _managed_site(db, ctx, payload.source_office_id)
        source_org = source.organization_id
        if source.id in payload.target_office_ids:
            raise ValidationError("Site sumber tidak boleh menjadi tujuan.")
        items = await _snapshot(db, source)

    if any(office.organization_id != source_org for office in targets):
        raise ForbiddenError("Sumber dan semua tujuan harus berada di organisasi yang sama.")
    if not items or len(items) > 200:
        raise ValidationError("Sumber harus memiliki 1–200 lantai dan paket aktif.")
    if payload.preview_token:
        locks = list(payload.target_office_ids)
        if payload.source_office_id:
            locks.append(payload.source_office_id)
        await db.execute(select(Office.id).where(Office.id.in_(locks)).order_by(Office.id).with_for_update())
        if payload.source_office_id:
            items = await _snapshot(db, source)

    sites = []
    states = []
    existing_by_site = {}
    for office in targets:
        existing = list(await db.scalars(select(CleaningArea).where(
            CleaningArea.office_id == office.id, CleaningArea.organization_id == source_org,
        ).order_by(CleaningArea.code)))
        snapshot = await _snapshot(db, office)
        existing_by_site[office.id] = existing
        rows = _plan_for_site(items, snapshot, existing)
        sites.append(dict(office_id=office.id, name=office.name, rows=rows))
        states.append([office.id, snapshot, [(row.code, row.status) for row in existing]])
    token = hashlib.sha256(json.dumps([items, states], default=str, sort_keys=True).encode()).hexdigest()
    added = sum(row["status"] == "add" for site in sites for row in site["rows"])
    result = dict(preview_token=token, sites=sites, added=added, applied=False)
    if not payload.preview_token:
        return result
    if token != payload.preview_token:
        raise ConflictError("Konfigurasi sumber atau tujuan berubah. Muat ulang pratinjau.")
    items_by_code = {item["code"]: item for item in items}
    for office, site in zip(targets, sites, strict=True):
        floors = {row.code: row.id for row in existing_by_site[office.id] if row.is_floor and row.status == "active"}
        for row in site["rows"]:
            if row["status"] != "add":
                continue
            values = dict(items_by_code[row["code"]])
            parent = values.pop("parent_code")
            area = await service.create_area(db, ctx, CleaningAreaCreate(
                **values, office_id=office.id, parent_area_id=floors.get(parent)), request)
            if area.is_floor:
                floors[area.code] = area.id
        await log_audit(db, ctx, action="cleaning.area_template_applied", resource_type="office",
                        resource_id=office.id, organization_id=source_org, request=request,
                        after={"source_office_id": str(payload.source_office_id) if payload.source_office_id else None,
                               "template_id": str(template.id) if template else None,
                               "added_codes": [row["code"] for row in site["rows"] if row["status"] == "add"]})
    return dict(result, applied=True)
