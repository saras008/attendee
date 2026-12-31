from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.models.entities import (
    AuditLog,
    Employee,
    GuardCheckpoint,
    Office,
    Organization,
    PatrolRoute,
    User,
)
from app.permissions.context import AUDITOR, SUPER_ADMIN, TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.services.audit_service import audit_payload
from app.schemas import AuditLogResponse, PaginatedResponse

router = APIRouter(prefix="/audit-logs", tags=["Audit"])


async def _lookup_names(db: AsyncSession, rows: list[AuditLog]) -> dict[tuple[str, UUID], str]:
    ids_by_type: dict[str, set[UUID]] = {
        "user": set(), "user_account": set(), "employee": set(), "office": set(), "organization": set(),
        "department": set(), "position": set(), "saved_view": set(),
        "patrol_route": set(), "guard_checkpoint": set(),
    }
    for row in rows:
        if row.actor_id:
            ids_by_type["user"].add(row.actor_id)
        if row.organization_id:
            ids_by_type["organization"].add(row.organization_id)
        if row.resource_id and row.resource_type in ids_by_type:
            ids_by_type[row.resource_type].add(row.resource_id)
        payload = {**(row.before_data or {}), **(row.after_data or {})}
        for key, value in payload.items():
            if not isinstance(value, str) or len(value) != 36:
                continue
            try:
                identifier = UUID(value)
            except ValueError:
                continue
            if key in {"route_id"}:
                ids_by_type["patrol_route"].add(identifier)
            elif key in {"checkpoint_id"}:
                ids_by_type["guard_checkpoint"].add(identifier)
            elif key in {"employee_id"}:
                ids_by_type["employee"].add(identifier)
            elif key in {"office_id"}:
                ids_by_type["office"].add(identifier)
    names: dict[tuple[str, UUID], str] = {}
    if ids_by_type["user"] or ids_by_type["user_account"]:
        uids = ids_by_type["user"] | ids_by_type["user_account"]
        for uid, full_name, email in (await db.execute(select(User.id, User.full_name, User.email).where(User.id.in_(uids)))).all():
            label = full_name or email
            names[("user", uid)] = label
            names[("user_account", uid)] = label
            names[("user_email", uid)] = email
    if ids_by_type["employee"]:
        for eid, full_name, number in (await db.execute(select(Employee.id, Employee.full_name, Employee.employee_number).where(Employee.id.in_(ids_by_type["employee"])))).all():
            names[("employee", eid)] = f"{full_name} ({number})"
    if ids_by_type["office"]:
        for oid, name in (await db.execute(select(Office.id, Office.name).where(Office.id.in_(ids_by_type["office"])))).all():
            names[("office", oid)] = name
    if ids_by_type["organization"]:
        for oid, name in (await db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(ids_by_type["organization"])))).all():
            names[("organization", oid)] = name
    if ids_by_type["patrol_route"]:
        for rid, name, code in (await db.execute(
            select(PatrolRoute.id, PatrolRoute.name, PatrolRoute.code)
            .where(PatrolRoute.id.in_(ids_by_type["patrol_route"]))
        )).all():
            names[("patrol_route", rid)] = f"{name} ({code})"
    if ids_by_type["guard_checkpoint"]:
        for cid, name, code in (await db.execute(
            select(GuardCheckpoint.id, GuardCheckpoint.name, GuardCheckpoint.code)
            .where(GuardCheckpoint.id.in_(ids_by_type["guard_checkpoint"]))
        )).all():
            names[("guard_checkpoint", cid)] = f"{name} ({code})"
    try:
        from app.models.entities import Department, Position, UserSavedView
        if ids_by_type["department"]:
            for did, name in (await db.execute(select(Department.id, Department.name).where(Department.id.in_(ids_by_type["department"])))).all():
                names[("department", did)] = name
        if ids_by_type["position"]:
            for pid, name in (await db.execute(select(Position.id, Position.name).where(Position.id.in_(ids_by_type["position"])))).all():
                names[("position", pid)] = name
        if ids_by_type["saved_view"]:
            for vid, name in (await db.execute(select(UserSavedView.id, UserSavedView.name).where(UserSavedView.id.in_(ids_by_type["saved_view"])))).all():
                names[("saved_view", vid)] = name
    except Exception:
        pass
    return names


@router.get("", response_model=PaginatedResponse[AuditLogResponse])
async def list_audit_logs(
    pagination: PaginationParams = Depends(),
    organization_id: UUID | None = Query(default=None),
    request_id: str | None = Query(default=None, pattern="^[a-f0-9]{32}$"),
    action: str | None = Query(default=None, max_length=100),
    resource_type: str | None = Query(default=None, max_length=100),
    actor_id: UUID | None = Query(default=None),
    resource_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if not ({SUPER_ADMIN, AUDITOR} & ctx.roles):
        raise ForbiddenError("Audit log access denied")
    stmt = select(AuditLog)
    if not ctx.is_super_admin:
        allowed = {g.organization_id for g in ctx.grants
                   if g.name == AUDITOR and g.organization_id == ctx.user.organization_id and not g.office_id}
        if not allowed:
            raise ForbiddenError("Organization-wide audit access required")
        stmt = stmt.where(AuditLog.organization_id.in_(allowed))
    if request_id:
        stmt = stmt.where(AuditLog.metadata_json["request_id"].as_string() == request_id)
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(AuditLog.organization_id == organization_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if resource_id:
        stmt = stmt.where(AuditLog.resource_id == resource_id)
    order = AuditLog.created_at.asc() if pagination.sort_dir == "asc" else AuditLog.created_at.desc()
    stmt = stmt.order_by(order, AuditLog.id)
    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (await db.scalars(
        stmt.limit(pagination.page_size).offset((pagination.page - 1) * pagination.page_size)
    )).all()
    names = await _lookup_names(db, list(rows))
    items = []
    for row in rows:
        resource_label = names.get((row.resource_type, row.resource_id)) if row.resource_id else None
        if not resource_label:
            payload = audit_payload(row.resource_type, row.after_data or row.before_data) or {}
            for key in ("name", "full_name", "email", "employee_number", "code", "label"):
                val = payload.get(key)
                if isinstance(val, str) and val.strip():
                    resource_label = val.strip()
                    break
        payload = {**(row.before_data or {}), **(row.after_data or {})}
        reference_labels = {}
        for key, value in payload.items():
            if not isinstance(value, str):
                continue
            try:
                identifier = UUID(value)
            except ValueError:
                continue
            lookup_type = {
                "route_id": "patrol_route",
                "checkpoint_id": "guard_checkpoint",
                "employee_id": "employee",
                "office_id": "office",
                "organization_id": "organization",
            }.get(key)
            if lookup_type and (label := names.get((lookup_type, identifier))):
                reference_labels[value] = label
        items.append(AuditLogResponse(
            id=row.id,
            organization_id=row.organization_id,
            organization_name=names.get(("organization", row.organization_id)),
            actor_id=row.actor_id,
            actor_name=names.get(("user", row.actor_id)) if row.actor_id else None,
            actor_email=names.get(("user_email", row.actor_id)) if row.actor_id else None,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            resource_label=resource_label,
            request_id=(row.metadata_json or {}).get("request_id"),
            category=(row.metadata_json or {}).get("category"),
            result=(row.metadata_json or {}).get("result"),
            before_data=audit_payload(row.resource_type, row.before_data),
            after_data=audit_payload(row.resource_type, row.after_data),
            ip_address=row.ip_address,
            reference_labels=reference_labels or None,
            created_at=row.created_at,
        ))
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=pages(total, pagination.page_size),
    )
