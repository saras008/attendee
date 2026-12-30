"""Versioned Cleaning standards and site-local effective dates."""

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.cleaning import templates
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import CleaningArea, CleaningAreaTemplate, CleaningStandardRollout, CleaningStandardVersion, Office
from app.permissions.context import HR_ADMIN
from app.schedules.services.team_workflow import _timezone
from app.services.audit_service import log_audit


def _hr(ctx):
    if not (ctx.is_super_admin or HR_ADMIN in ctx.roles):
        raise ForbiddenError("Standar kontrak memerlukan akses HR.")


def _digest(data):
    return hashlib.sha256(json.dumps(data, default=str, sort_keys=True).encode()).hexdigest()


def _configuration(item):
    return {key: value for key, value in item.items() if key != "contract_required_codes"}


async def revision(db, ctx, id_, version=None):
    _hr(ctx)
    template = await db.get(CleaningAreaTemplate, id_)
    if not template or not ctx.can_manage_organization(template.organization_id):
        raise NotFoundError("Template tidak ditemukan.")
    query = select(CleaningStandardVersion).where(CleaningStandardVersion.template_id == id_)
    if version is not None:
        query = query.where(CleaningStandardVersion.version == version)
    item = await db.scalar(query.order_by(CleaningStandardVersion.version.desc()).limit(1))
    if not item:
        raise NotFoundError("Versi standar tidak ditemukan.")
    return template, item


async def publish(db, ctx, template_id, payload, request):
    ctx.assert_read_only()
    template, _ = await revision(db, ctx, template_id)
    await db.refresh(template, with_for_update=True)
    _, current = await revision(db, ctx, template_id)
    if current.version != payload.expected_version:
        raise ConflictError("Standar sudah berubah. Muat ulang sebelum menerbitkan versi baru.")
    office = await templates._managed_site(db, ctx, payload.source_office_id)
    if office.organization_id != template.organization_id:
        raise ForbiddenError("Site sumber harus berada dalam organisasi template.")
    items = await templates._snapshot(db, office)
    if not items or len(items) > 200:
        raise ValidationError("Site sumber harus memiliki 1–200 lantai dan paket aktif.")
    requested = {(item.area_code, item.item_code) for item in payload.required_items}
    valid = {(area["code"], point["code"]) for area in items for point in area["checklist_items"]}
    if not requested <= valid:
        raise ValidationError("Item kontrak harus tersedia pada checklist site sumber.")
    for area in items:
        required = sorted(code for name, code in requested if name == area["code"])
        area["contract_required_codes"] = required
        area["checklist_items"] = [dict(point, required=True) if point["code"] in required else point
                                   for point in area["checklist_items"]]
    next_ = CleaningStandardVersion(template_id=template.id, version=current.version + 1,
                                    items=items, created_by=ctx.user.id)
    db.add(next_)
    await db.flush()
    await log_audit(db, ctx, action="cleaning.standard_version_published", resource_type="cleaning_area_template",
                    organization_id=office.organization_id, resource_id=template.id, request=request,
                    after={"version": next_.version, "required_items": [list(item) for item in sorted(requested)]})
    return describe(next_)


def describe(row):
    return dict(template_id=row.template_id, version=row.version, items=row.items, created_at=row.created_at)


async def catalog(db, ctx, template_id):
    _, current = await revision(db, ctx, template_id)
    return dict(current_version=current.version, versions=[describe(row) for row in await db.scalars(
        select(CleaningStandardVersion).where(CleaningStandardVersion.template_id == template_id)
        .order_by(CleaningStandardVersion.version.desc()),
    )])


async def _plan(db, office, version):
    previous = await db.scalar(select(CleaningStandardRollout).where(
        CleaningStandardRollout.office_id == office.id,
        CleaningStandardRollout.template_id == version.template_id,
        CleaningStandardRollout.status.in_(("active", "review")),
    ).order_by(CleaningStandardRollout.effective_date.desc(), CleaningStandardRollout.created_at.desc()).limit(1))
    old = previous.baseline if previous else {}
    areas = {row.code: row for row in await db.scalars(select(CleaningArea).where(
        CleaningArea.office_id == office.id, CleaningArea.organization_id == office.organization_id,
    ))}
    owners = dict((await db.execute(select(CleaningStandardRollout.id, CleaningStandardRollout.template_id).where(
        CleaningStandardRollout.id.in_({area.standard_rollout_id for area in areas.values() if area.standard_rollout_id}),
    ))).all())
    current = {item["code"]: item for item in await templates._snapshot(db, office)}
    available_floors = {area.code for area in areas.values() if area.is_floor and area.status == "active"}
    conflicts = templates.area_conflicts(version.items, list(areas.values()))
    plan = []
    for raw in version.items:
        item = _configuration(raw)
        code, parent = item["code"], item["parent_code"]
        existing = areas.get(code)
        status, reason = "review", "Penyesuaian lokal perlu ditinjau."
        if code in conflicts:
            reason = conflicts[code]
        elif parent and parent not in available_floors:
            reason = "Lantai tidak tersedia."
        elif existing is None:
            status, reason = "add", None
            if item["is_floor"]:
                available_floors.add(code)
        elif existing.standard_rollout_id and owners.get(existing.standard_rollout_id) != version.template_id:
            reason = "Area dikelola oleh template lain."
        elif (existing.is_floor != item["is_floor"] or existing.status != "active"):
            reason = "Kode dipakai oleh jenis area berbeda atau area tidak aktif."
        elif current.get(code) == item:
            status, reason = "adopt", None
        elif code in old and current.get(code) == _configuration(old[code]):
            status, reason = "update", None
        plan.append(dict(code=code, name=item["name"], status=status, reason=reason,
                         required_codes=raw.get("contract_required_codes", [])))
    new_codes = {item["code"] for item in version.items}
    plan.extend(dict(code=code, name=areas[code].name, status="review",
                     reason="Area tidak ada pada versi baru. Data site tetap tersimpan.", required_codes=[])
                for code in sorted(old.keys() - new_codes) if code in areas)
    return plan, areas, _digest([plan, current, old])


async def schedule(db, ctx, payload, request):
    template, version = await revision(db, ctx, payload.template_id, payload.version)
    offices = [await templates._managed_site(db, ctx, id_) for id_ in sorted(payload.office_ids)]
    today = datetime.now(timezone.utc)
    if any(office.organization_id != template.organization_id for office in offices):
        raise ForbiddenError("Site dan template harus berada dalam organisasi yang sama.")
    if any(payload.effective_date < today.astimezone(_timezone(office)).date() for office in offices):
        raise ValidationError("Tanggal efektif harus hari ini atau setelahnya dalam zona waktu site.")
    if payload.preview_token:
        ctx.assert_read_only()
        await db.execute(select(Office.id).where(Office.id.in_(payload.office_ids)).order_by(Office.id).with_for_update())
    entries, fingerprints = [], {}
    for office in offices:
        pending = await db.scalar(select(CleaningStandardRollout.id).where(
            CleaningStandardRollout.office_id == office.id, CleaningStandardRollout.template_id == template.id,
            CleaningStandardRollout.status == "scheduled",
        ))
        if pending:
            raise ConflictError(f"{office.name} sudah memiliki versi yang dijadwalkan.")
        max_applied = await db.scalar(select(func.max(CleaningStandardRollout.version)).where(
            CleaningStandardRollout.office_id == office.id, CleaningStandardRollout.template_id == template.id,
            CleaningStandardRollout.status.in_(("active", "review")),
        ))
        if max_applied is not None and version.version < max_applied:
            raise ConflictError(f"{office.name} sudah memakai versi yang lebih baru.")
        plan, _, fingerprint = await _plan(db, office, version)
        entries.append(dict(office_id=office.id, office_name=office.name, rows=plan))
        fingerprints[str(office.id)] = fingerprint
    token = _digest([template.id, version.version, payload.effective_date, fingerprints])
    if payload.preview_token:
        if payload.preview_token != token:
            raise ConflictError("Konfigurasi site berubah. Tinjau ulang pratinjau.")
        for office, entry in zip(offices, entries, strict=True):
            rollout = CleaningStandardRollout(office_id=office.id, template_id=template.id,
                        version=version.version, effective_date=payload.effective_date, created_by=ctx.user.id,
                        plan=entry["rows"], baseline={"fingerprint": fingerprints[str(office.id)]})
            db.add(rollout)
            await db.flush()
            await log_audit(db, ctx, action="cleaning.standard_scheduled", resource_type="office",
                            organization_id=office.organization_id, resource_id=office.id, request=request,
                            after={"rollout_id": str(rollout.id), "effective_date": str(rollout.effective_date),
                                   "version": rollout.version})
            await activate_due(db, office)
    return dict(preview_token=token, sites=entries, scheduled=bool(payload.preview_token))


async def activate_due(db, office):
    """Apply approved changes inside the site transaction on or after its local date."""
    today = datetime.now(timezone.utc).astimezone(_timezone(office)).date()
    query = select(CleaningStandardRollout).where(
        CleaningStandardRollout.office_id == office.id, CleaningStandardRollout.status == "scheduled",
        CleaningStandardRollout.effective_date <= today,
    ).order_by(CleaningStandardRollout.effective_date, CleaningStandardRollout.id)
    if not await db.scalar(query.with_only_columns(CleaningStandardRollout.id).limit(1)):
        return
    await db.scalar(select(Office.id).where(Office.id == office.id).with_for_update())
    for rollout in await db.scalars(query.with_for_update()):
        version = await db.get(CleaningStandardVersion, (rollout.template_id, rollout.version))
        plan, areas, fingerprint = await _plan(db, office, version)
        items = {item["code"]: item for item in version.items}
        if fingerprint != rollout.baseline.get("fingerprint"):
            rollout.status = "blocked"
            rollout.plan = [dict(code="", name=office.name, status="review",
                                 reason="Konfigurasi berubah setelah konfirmasi. Buat pratinjau baru.", required_codes=[])]
            rollout.baseline = {}
            continue
        baseline = {}
        for row in plan:
            if row["status"] not in ("adopt", "add", "update"):
                continue
            raw = items[row["code"]]
            values = _configuration(raw)
            code, parent = values.pop("code"), values.pop("parent_code")
            values["parent_area_id"] = areas[parent].id if parent else None
            area = areas.get(code)
            if area is None:
                area = CleaningArea(office_id=office.id, organization_id=office.organization_id, code=code,
                                    created_by=rollout.created_by, **values)
                db.add(area)
                areas[code] = area
            elif row["status"] == "update":
                for key, value in values.items():
                    setattr(area, key, value)
                area.checklist_version += 1
            area.standard_rollout_id = rollout.id
            baseline[code] = raw
            await db.flush()
        rollout.plan, rollout.baseline = plan, baseline
        rollout.status = "review" if any(row["status"] == "review" for row in plan) else "active"
        await log_audit(db, None, action="cleaning.standard_effective", resource_type="office",
                        organization_id=office.organization_id, resource_id=office.id, actor_id=rollout.created_by,
                        after={"rollout_id": str(rollout.id), "version": rollout.version, "status": rollout.status})
    await db.flush()


async def ensure_contract_items(db, area, items):
    if not area.standard_rollout_id:
        return
    rollout = await db.get(CleaningStandardRollout, area.standard_rollout_id)
    policy = rollout.baseline.get(area.code, {}) if rollout else {}
    required = set(policy.get("contract_required_codes", []))
    required_by_code = {item["code"]: item for item in policy.get("checklist_items", ()) if item["code"] in required}
    actual = {item["code"]: item for item in items}
    if any(actual.get(code) != value for code, value in required_by_code.items()):
        raise ValidationError("Item wajib kontrak hanya dapat diubah melalui versi standar HR.")


async def site_rollouts(db, office):
    rows = (await db.execute(select(CleaningStandardRollout, CleaningAreaTemplate.name)
                            .join(CleaningAreaTemplate, CleaningAreaTemplate.id == CleaningStandardRollout.template_id)
                            .where(CleaningStandardRollout.office_id == office.id)
                            .order_by(CleaningStandardRollout.created_at.desc()).limit(50))).all()
    return [dict(id=row.id, template_id=row.template_id, template_name=name, version=row.version,
                 effective_date=row.effective_date, status=row.status, rows=row.plan) for row, name in rows]
