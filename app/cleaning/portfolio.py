"""Scoped site discovery and floor progress for Cleaning."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select

from app.cleaning import service
from app.core.exceptions import ForbiddenError
from app.models.entities import CleaningArea, ClientCompany, ClientServiceContract, CleaningAreaAssignment, Office, RosterAssignment
from app.permissions.context import HR_ADMIN
from app.repositories.base import paginate


async def sites(db, ctx, *, client, search, page, page_size):
    allowed = ctx.office_ids or ctx.employee_office_ids
    if not (ctx.is_super_admin or ctx.roles & (service.MANAGE_ROLES | service.TEAM_ROLES)):
        raise ForbiddenError("Akses pengelolaan kebersihan diperlukan.")
    stmt = select(Office).where(Office.status == "active", Office.deleted_at.is_(None))
    if not ctx.is_super_admin:
        stmt = stmt.where(Office.organization_id.in_(ctx.organization_ids))
        if HR_ADMIN not in ctx.roles:
            stmt = stmt.where(Office.id.in_(allowed))
    if search:
        stmt = stmt.where(or_(Office.name.icontains(search, autoescape=True), Office.code.icontains(search, autoescape=True)))
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    if client:
        stmt = stmt.where(select(ClientServiceContract.id).join(ClientCompany,
            ClientCompany.id == ClientServiceContract.client_company_id).where(
            ClientServiceContract.office_id == Office.id, ClientServiceContract.organization_id == Office.organization_id,
            ClientServiceContract.service_line == "cleaning", ClientServiceContract.status == "active",
            ClientServiceContract.start_date <= today,
            or_(ClientServiceContract.end_date.is_(None), ClientServiceContract.end_date >= today),
            ClientCompany.name.icontains(client, autoescape=True),
        ).exists())
    offices, total = await paginate(db, stmt.order_by(Office.name, Office.id), page, page_size)
    configured = set(await db.scalars(select(CleaningArea.office_id).where(
        CleaningArea.office_id.in_({office.id for office in offices}), CleaningArea.status == "active",
        CleaningArea.is_floor.is_(False),
    )))
    with_checklist = set(await db.scalars(select(CleaningArea.office_id).where(
        CleaningArea.office_id.in_(configured), CleaningArea.status == "active",
        CleaningArea.is_floor.is_(False), func.json_array_length(CleaningArea.checklist_items) > 0,
    )))
    assigned = set(await db.scalars(select(CleaningAreaAssignment.office_id)
        .join(RosterAssignment, RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id)
        .where(CleaningAreaAssignment.office_id.in_(configured), CleaningAreaAssignment.status == "active",
               CleaningAreaAssignment.replaced_at.is_(None), RosterAssignment.duty_date == today,
               RosterAssignment.status.in_(service.ASSIGNMENT_STATUSES))))
    return [dict(id=office.id, name=office.name, code=office.code, ready=office.id in configured,
                 readiness="no_area" if office.id not in configured else "no_checklist" if office.id not in with_checklist
                 else "no_assignment" if office.id not in assigned else "assigned")
            for office in offices], total


def floor_progress(areas, tasks, shift_ids):
    result = []
    for floor in (area for area in areas if area.is_floor):
        children = {area.id for area in areas if area.parent_area_id == floor.id}
        if not children:
            continue
        for shift_id in shift_ids:
            relevant = [task for task in tasks if task.shift_id == shift_id and task.area_id in children and not task.replaced_at]
            completed = {task.area_id for task in relevant if task.work_status == "completed"
                         and (not task.inspection_required or task.inspection_status == "accepted")
                         and len(task.members or [task.employee_id]) >= task.workers_required
                         and task.inspection_status != "rework"}
            awaiting_review = {task.area_id for task in relevant if task.work_status == "completed"
                               and task.inspection_required and task.inspection_status in ("pending", "awaiting_hr")
                               and len(task.members or [task.employee_id]) >= task.workers_required}
            count = len(children)
            pending = len(completed | awaiting_review) == count and bool(awaiting_review)
            result.append(dict(floor_id=floor.id, name=floor.name, shift_id=shift_id,
                               total=count, completed=len(completed),
                               status="completed" if len(completed) == count else "pending" if pending else "in_progress"))
    return result
