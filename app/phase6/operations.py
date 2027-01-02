"""Roster-based service reports. Count duties once, even with multiple scans."""
from collections import defaultdict
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import aliased

from app.cleaning.inspection_state import latest_decision
from app.core.exceptions import ForbiddenError
from app.core.timezones import local_today
from app.models.entities import (
    AttendanceRecord as A, BkoAssignment as B, CleaningActivity, CleaningAreaAssignment as Area,
    ClientServiceContract as Contract, Employee, Office, PatrolRouteAssignment as Route,
    PatrolScan, RosterAssignment as R, SosEvent,
)
from app.phase6 import services, report_modes


async def operations(db, ctx, start, end, organization_id, office_id):
    personal = report_modes.report_permissions(ctx)["reports.personal_detail"]
    filters = [R.duty_date.between(start, end),
               R.status.in_(("assigned", "checked_in", "checked_out", "completed", "missed"))]
    if organization_id:
        if not ctx.can_access_organization(organization_id):
            raise ForbiddenError("Organisasi di luar cakupan")
        filters.append(R.organization_id == organization_id)
    if office_id:
        filters.append(R.office_id == office_id)
    contract = [Contract.office_id == R.office_id, Contract.organization_id == R.organization_id,
                Contract.service_line == R.service_line, Contract.start_date <= R.duty_date,
                or_(Contract.end_date.is_(None), Contract.end_date >= R.duty_date),
                Contract.status == "active"]
    if ctx.is_client_viewer:
        from app.client_portal.service import _client_contract_scope, ambiguous_duty
        today = local_today()
        company, scope = await _client_contract_scope(db, ctx, today=today)
        if office_id and office_id not in scope:
            raise ForbiddenError("Lokasi di luar kontrak")
        if not scope:
            return {"services": [], "bko": []}
        filters.extend([~ambiguous_duty(company.id), R.organization_id == ctx.organization_id,
                        or_(*(and_(R.office_id == office, R.service_line.in_(lines))
                              for office, lines in scope.items()))])
        contract.extend([Contract.client_company_id == company.id,
                         or_(Contract.end_date.is_(None), Contract.end_date >= today)])
        filters.append(select(Contract.id).where(*contract).correlate(R).exists())
    else:
        if ctx.can_read_dashboard:
            from app.phase6.service_access import actor_line
            line = await actor_line(db, ctx)
            if line:
                filters.append(R.service_line == line)
        filters.append(R.employee_id.in_(services.report_employee_ids(ctx).correlate(None)))
        if not ctx.is_super_admin:
            filters.append(R.organization_id.in_(ctx.organization_ids))
            if not ctx.organization_wide_reports:
                allowed = ctx.report_office_ids
                if office_id and office_id not in allowed:
                    raise ForbiddenError("Lokasi di luar cakupan")
                filters.append(R.office_id.in_(allowed))
    old = aliased(Employee)
    query = (select(R, Office.name, Office.timezone, Employee.full_name, A, B, old.full_name, Contract.id, Contract.contract_reference)
             .select_from(R).join(Office, and_(Office.id == R.office_id, Office.organization_id == R.organization_id))
             .join(Employee, and_(Employee.id == R.employee_id, Employee.organization_id == R.organization_id))
             .outerjoin(A, and_(A.id == R.attendance_record_id, A.employee_id == R.employee_id,
                                A.organization_id == R.organization_id, A.office_id == R.office_id,
                                A.attendance_date == R.duty_date, A.assignment_review_required.is_(False)))
             .outerjoin(B, and_(B.id == R.bko_assignment_id, B.office_id == R.office_id,
                                B.organization_id == R.organization_id, B.replacement_employee_id == R.employee_id))
             .outerjoin(old, and_(old.id == B.replaces_employee_id, old.organization_id == R.organization_id,
                                  old.id.in_(services.report_employee_ids(ctx).correlate(None))))
             .outerjoin(Contract, and_(*contract))
             .where(*filters, Office.deleted_at.is_(None)).order_by(Office.name, R.service_line, R.planned_start))
    groups, duties, bko = {}, {}, []
    people = defaultdict(set)
    origins = {}
    for r, site, zone, name, a, b, replaced, contract_id, reference in await db.execute(query):
        if r.id in duties:
            duties[r.id]["contract"] = "Beberapa kontrak"
            continue
        key = (r.office_id, r.service_line, contract_id)
        g = groups.setdefault(key, dict(office=site, line=r.service_line, scheduled=0, present=0,
            late=0, replacements=0, additions=0, contract=reference, overtime=0, routes=0,
            finalized=0, scans=0, incidents=0, sos=0, areas=0, completed=0, rework=0, checklist=0, inspection=0, issue=0))
        if reference != g["contract"]:
            g["contract"] = "Beberapa periode atau kontrak"
        duties[r.id] = g
        people[key].add(r.employee_id)
        g["scheduled"] += 1
        if a and a.actual_check_in and a.attendance_status in ("present", "late") and a.approval_status not in ("pending", "rejected"):
            g["present"] += 1
            g["late"] += int(a.attendance_status == "late")
            g["overtime"] += a.overtime_minutes
        if not b:
            continue
        g["replacements" if b.replaces_employee_id else "additions"] += 1
        if personal:
            origin = (b.metadata_json or {}).get("origin")
            if origin and origin not in origins:
                place = await db.get(Office, UUID(origin))
                origins[origin] = place.name if place and place.organization_id == r.organization_id and ctx.can_access_office(place.organization_id, place.id) else None
            bko.append(dict(id=b.id, zone=zone, confirmed=(b.metadata_json or {}).get("confirmed_at"),
                can_confirm=report_modes.report_permissions(ctx)["reports.approve"] and not ctx.is_auditor
                and b.created_by != ctx.user.id and b.status != "cancelled", name=name, office=site, origin=origins.get(origin),
                cross=origin != str(r.office_id) if origin else None, replaced=replaced,
                kind="Pengganti" if b.replaces_employee_id else "Tambahan", reason=b.reason,
                start=r.planned_start, end=r.planned_end, status=b.status, duty=r.status,
                check_in=a.actual_check_in if a else None, check_out=a.actual_check_out if a else None,
                approval=a.approval_status if a else None))
    scope_ids = select(R.id).where(*filters).correlate(None)
    routes, areas, alerts = set(), set(), set()
    for rid, route, done, scan, finding in await db.execute(
        select(R.id, Route.id, Route.finalized_at, PatrolScan.id, PatrolScan.finding_status)
        .join_from(R, Route, and_(Route.roster_assignment_id == R.id, Route.office_id == R.office_id,
            Route.organization_id == R.organization_id, Route.employee_id == R.employee_id))
        .outerjoin(PatrolScan, and_(PatrolScan.route_assignment_id == Route.id,
            PatrolScan.organization_id == R.organization_id, PatrolScan.office_id == R.office_id,
            PatrolScan.employee_id == R.employee_id)).where(R.id.in_(scope_ids), R.service_line == "security")
    ):
        if rid not in duties:
            continue
        g = duties[rid]
        if route not in routes:
            routes.add(route)
            g["routes"] += 1
            g["finalized"] += int(bool(done))
        g["scans"] += int(bool(scan))
        g["incidents"] += int(finding == "incident")
    for rid, event in await db.execute(select(R.id, SosEvent.id).join_from(R, SosEvent, and_(
        SosEvent.office_id == R.office_id, SosEvent.employee_id == R.employee_id,
        SosEvent.organization_id == R.organization_id, SosEvent.triggered_at >= R.planned_start,
        SosEvent.triggered_at < R.planned_end)).where(R.id.in_(scope_ids), R.service_line == "security")):
        if rid in duties and event not in alerts:
            alerts.add(event)
            duties[rid]["sos"] += 1
    activities = defaultdict(list)
    for rid, area, activity in await db.execute(select(R.id, Area, CleaningActivity)
        .join_from(R, Area, and_(Area.roster_assignment_id == R.id, Area.organization_id == R.organization_id,
                                Area.office_id == R.office_id, Area.replaced_at.is_(None), Area.status == "active"))
        .outerjoin(CleaningActivity, and_(CleaningActivity.area_assignment_id == Area.id,
                                         CleaningActivity.organization_id == R.organization_id))
        .where(R.id.in_(scope_ids), R.service_line == "cleaning")
        .order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc())):
        if rid not in duties:
            continue
        if area not in areas:
            duties[rid]["areas"] += 1
            areas.add(area)
        if activity:
            activities[(rid, area)].append(activity)
            if activity.activity_type in ("checklist", "inspection", "issue"):
                duties[rid][activity.activity_type] += 1
            if activity.activity_type == "inspection" and activity.payload.get("decision") == "rework":
                duties[rid]["rework"] += 1
    for (rid, area), history in activities.items():
        checklist = next((a for a in history if a.activity_type == "checklist"), None)
        if not checklist:
            continue
        required = {i["code"] for i in area.checklist_snapshot if i.get("required", True)}
        review = latest_decision(history, checklist)
        if required <= set(checklist.payload.get("completed_item_codes", [])) and (
            review.payload["decision"] == "accepted" if review else not area.inspection_required
        ):
            duties[rid]["completed"] += 1
    if not ctx.is_client_viewer and ctx.can_read_dashboard:
        from app.models.site_performance import WorkOutput
        agreements = {k[2] for k in groups if k[1] == "manpower" and k[2]}
        if agreements:
            totals = defaultdict(lambda: [0, 0])
            for item in await db.scalars(select(WorkOutput).where(
                WorkOutput.contract_id.in_(agreements), WorkOutput.duty_date.between(start, end),
                WorkOutput.rejected.is_not(None),
            )):
                group = (item.office_id, "manpower", item.contract_id)
                if group not in groups or not set(item.members) <= {str(p) for p in people[group]}:
                    continue
                values = totals[group, item.task, item.unit, item.conditions]
                values[0] += item.reported - item.rejected
                values[1] += item.target
            for (group, task, unit, conditions), (accepted, target) in totals.items():
                groups[group].setdefault("productivity", []).append({
                    "task": task, "unit": unit, "conditions": conditions, "accepted": accepted,
                    "target": target, "percent": round(100 * accepted / target, 2),
                })
    for key, g in groups.items():
        g["shortfall"] = g["scheduled"] - g["present"]
        g["people"] = len(people[key])
        g["coverage"] = round(100 * g["present"] / g["scheduled"], 1)
        if not personal:
            g.pop("overtime")
    return {"services": list(groups.values()), "bko": bko}

