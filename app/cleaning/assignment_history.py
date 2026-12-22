"""Scoped assignment and inspection history for Cleaning managers."""

from sqlalchemy import String, select

from app.cleaning import service
from app.core.exceptions import ForbiddenError
from app.models.entities import AuditLog, CleaningActivity, CleaningAreaAssignment, CleaningStandardRollout, Employee, User


async def history(db, ctx, assignment_id):
    assignment, area, roster, office, *_ = await service._authorize_area_assignment(db, ctx, assignment_id, allow_supervisor=True)
    if not (service._can_manage_office(ctx, assignment.organization_id, assignment.office_id)
            or await service._supervises_assignment(db, ctx, assignment, roster)):
        raise ForbiddenError("Riwayat penugasan memerlukan akses pengelola tim.")
    ids = {assignment.id}
    previous_id = assignment.replaces_assignment_id
    while previous_id and previous_id not in ids:
        previous = await db.get(CleaningAreaAssignment, previous_id)
        if previous is None or (previous.organization_id, previous.office_id, previous.cleaning_area_id) != (
            assignment.organization_id, assignment.office_id, assignment.cleaning_area_id
        ):
            break
        ids.add(previous.id)
        previous_id = previous.replaces_assignment_id
    events = list(await db.scalars(select(AuditLog).where(
        AuditLog.organization_id == assignment.organization_id, AuditLog.resource_type == "cleaning_area_assignment",
        AuditLog.resource_id.in_(ids), AuditLog.action.in_((
            "cleaning.area_assignment_created", "cleaning.area_assignment_replaced",
            "cleaning.area_assignment_reordered", "cleaning.package_members_changed",
        )),
    ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(200)))
    activity = list(await db.scalars(select(CleaningActivity).where(
        CleaningActivity.organization_id == assignment.organization_id, CleaningActivity.area_assignment_id.in_(ids),
        CleaningActivity.activity_type.in_(("checklist", "inspection", "photo")),
    ).order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc()).limit(200)))
    actors = {event.actor_id for event in events} | {item.actor_user_id for item in activity}
    names = dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(actors)))).all())
    employee_ids = set()
    for event in events:
        for value in (event.before_data or {}, event.after_data or {}):
            employee_ids.update(value.get("employee_ids", []))
            if value.get("employee_id"):
                employee_ids.add(value["employee_id"])
    employee_names = {str(id_): name for id_, name in (await db.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.cast(String).in_(employee_ids), Employee.organization_id == assignment.organization_id,
    ))).all()}
    rollout = await db.get(CleaningStandardRollout, assignment.standard_rollout_id) if assignment.standard_rollout_id else None
    records = []
    for event in events:
        before, after = event.before_data or {}, event.after_data or {}
        def workers(data):
            ids = data.get("employee_ids") or ([data["employee_id"]] if data.get("employee_id") else [])
            return [employee_names.get(id_, id_) for id_ in ids]
        records.append(dict(id=event.id, action=event.action, actor=names.get(event.actor_id), at=event.created_at,
                            reason=after.get("reason"), before=workers(before), after=workers(after)))
    for item in activity:
        records.append(dict(id=item.id, action=item.activity_type, actor=names.get(item.actor_user_id), at=item.created_at,
                            items=item.payload.get("new_item_codes", item.payload.get("completed_item_codes", [])),
                            decision=item.payload.get("decision"), photo_phase=item.payload.get("photo_phase"),
                            rework_photo_phases=item.payload.get("rework_photo_phases", []), reason=item.payload.get("notes") or item.payload.get("note")))
    records.sort(key=lambda item: item["at"], reverse=True)
    return dict(area_name=area.name, timezone=office.timezone, checklist_version=assignment.checklist_version,
                standard_version=rollout.version if rollout else None,
                checklist_items=assignment.checklist_snapshot, events=records)
