"""Policy authoring and preview. Publishing is deliberately separate from attendance."""
from uuid import uuid4

from sqlalchemy import func, select

from app.attendance.schemas import PolicyDraft, PolicyPreview, PolicyRules
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.entities import AttendancePolicyVersion as Version
from app.models.entities import Office, Organization, Position
from app.repositories.tenant import require_active_organization
from app.services._utils import snapshot
from app.services.audit_service import log_audit


async def lock_organization(db, org_id):
    # Serialize numbering and code allocation across legacy edits and new drafts.
    await db.scalar(select(Organization.id).where(Organization.id == org_id).with_for_update(key_share=True))


async def next_number(db, org_id, series_id):
    last = await db.scalar(select(func.max(Version.version)).where(
        Version.organization_id == org_id, Version.series_id == series_id
    ))
    return (last or 0) + 1


async def record_legacy(db, policy, reason):
    version = Version(
        organization_id=policy.organization_id, series_id=policy.id,
        version=await next_number(db, policy.organization_id, policy.id),
        code=policy.code, name=policy.name, office_id=policy.office_id,
        effective_from=policy.effective_from, effective_until=policy.effective_until,
        status=policy.status, legacy=True, needs_review=True, reason=reason,
        rules=PolicyRules.model_validate(policy, from_attributes=True).model_dump(),
    )
    db.add(version)
    await db.flush()


async def validate_scope(db, org_id, office_id, position_id):
    office = None
    for model, key in ((Office, office_id), (Position, position_id)):
        if key is None:
            continue
        row = await db.scalar(select(model).where(
            model.id == key, model.organization_id == org_id, model.deleted_at.is_(None)
        ))
        if row is None:
            raise ValidationError("Invalid policy scope")
        if model is Office:
            office = row
    return office


async def create_draft(db, ctx, org_id, payload: PolicyDraft, request):
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    await lock_organization(db, org_id)
    await require_active_organization(db, org_id)
    await validate_scope(db, org_id, payload.office_id, payload.position_id)
    code = payload.code.upper()
    previous = await db.scalar(select(Version).where(
        Version.organization_id == org_id, Version.code == code
    ).order_by(Version.version.desc()).limit(1))
    if previous and previous.approval_status == "pending":
        raise ConflictError("Selesaikan pengajuan yang menunggu persetujuan terlebih dahulu.")
    if previous and (previous.office_id, previous.position_id) != (
        payload.office_id, payload.position_id
    ):
        raise ConflictError("Policy code belongs to another scope")
    series = previous.series_id if previous else uuid4()
    version = Version(
        organization_id=org_id, series_id=series, code=code, status="draft",
        version=await next_number(db, org_id, series),
        rules=payload.rules.model_dump(exclude_unset=payload.office_id is not None),
        **payload.model_dump(exclude={"code", "rules"}),
    )
    db.add(version)
    await db.flush()
    entry = await log_audit(db, ctx, action="attendance_policy.drafted", resource_type="attendance_policy",
                    resource_id=series, organization_id=org_id, after=snapshot(version), request=request)
    entry.metadata_json = {"roles": sorted(ctx.roles)}
    return snapshot(version)


def merge_rules(layers, office):
    values, sources = {}, {}
    for layer in layers:
        scope = "position" if layer.position_id else "office" if layer.office_id else "organization"
        source = dict(scope=scope, version_id=str(layer.id) if layer.id else None, version=layer.version, code=layer.code)
        for key, value in layer.rules.items():
            values[key], sources[key] = value, source
        if layer.legacy and office and office.geofence_override_enabled:
            values["geofence_radius_meters"] = office.geofence_radius
            sources["geofence_radius_meters"] = dict(scope="legacy_office", office_id=str(office.id))
    return {"rules": values, "sources": sources}


async def preview(db, ctx, org_id, payload: PolicyPreview):
    ctx.assert_org_manage(org_id)
    office = await validate_scope(db, org_id, payload.office_id, payload.position_id)
    layers = await effective_layers(db, org_id, payload)
    if not layers:
        raise NotFoundError("No base policy for this date")
    return merge_rules(layers, office)


async def effective_layers(db, org_id, payload: PolicyPreview):
    """Live callers never pass draft IDs. Approved versions supersede legacy by scope."""
    rows = await db.scalars(candidate_versions(org_id, payload.draft_ids).where(
        Version.office_id.is_(None) | (Version.office_id == payload.office_id),
        Version.position_id.is_(None) | (Version.position_id == payload.position_id),
        Version.effective_from <= payload.on_date,
    ))
    return select_layers(rows, payload.on_date, len(payload.draft_ids))


def candidate_versions(org_id, draft_ids=()):
    # Select the most recent legacy snapshot before filtering status or scope.
    # An inactive or moved legacy policy must never resurrect its earlier state.
    ranked = select(
        Version.id,
        func.row_number().over(
            partition_by=Version.series_id, order_by=Version.version.desc()
        ).label("rank"),
    ).where(Version.organization_id == org_id, Version.legacy.is_(True)).subquery()
    current = select(ranked.c.id).where(ranked.c.rank == 1)
    return select(Version).where(
        Version.organization_id == org_id,
        (Version.id.in_(current) | Version.id.in_(draft_ids) |
         (Version.legacy.is_(False) & (Version.status == "active") &
          (Version.approval_status == "approved"))),
    ).order_by(Version.effective_from, Version.created_at)


def select_layers(rows, day, draft_count=0):
    layers, drafts, approved = {}, set(), set()
    for row in rows:
        if row.effective_from > day:
            continue
        level = int(row.office_id is not None) + int(row.position_id is not None)
        if row.legacy:
            if level in approved or row.status != "active" or day >= row.effective_until:
                continue
        elif row.effective_until and day > row.effective_until:
            continue
        elif row.status == "active" and row.approval_status == "approved":
            if level in approved:
                raise ConflictError("Overlapping approved policies for the same scope")
            approved.add(level)
        elif row.status == "draft":
            if level in drafts:
                raise ConflictError("Select only one draft per scope")
            drafts.add(level)
        else:
            continue
        if row.status == "draft" or level not in drafts:
            layers[level] = row
    if len(drafts) != draft_count:
        raise ValidationError("Invalid draft selection for this date and scope")
    if (drafts or approved) and 0 not in layers and not (1 in layers and layers[1].legacy):
        raise NotFoundError("No base policy for this date")
    return [layers[key] for key in sorted(layers)]


async def check_code(db, org_id, code):
    query = select(Version.id).where(Version.organization_id == org_id, Version.code == code)
    if await db.scalar(query.limit(1)):
        raise ConflictError("Policy code already reserved")


async def history(db, ctx, org_id, code):
    ctx.assert_org_manage(org_id)
    rows = await db.scalars(select(Version).where(
        Version.organization_id == org_id, Version.code == code.upper()
    ).order_by(Version.version.desc()))
    return [snapshot(row) for row in rows]
