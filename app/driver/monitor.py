"""Driver operations by placement. No coordinates from other placements are returned."""
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import String, cast, or_, select

from app.biometrics.services._common import utcnow
from app.core.exceptions import ForbiddenError
from app.driver.alerts import show
from app.driver.policy import require_enabled
from app.driver.reviews import values
from app.driver.scope import monitor_enabled, reviewers
from app.driver.trips import context, database, driver
from app.models.entities import (
    AttendanceBreak,
    AttendanceEvent,
    ClientCompany,
    ClientServiceContract,
    DriverAlert,
    DriverCorrection,
    DriverOrder,
    DriverPermit,
    DriverTrip,
    DriverVehicle,
    Employee,
    EmployeeOffice,
    Office,
)
from app.models.entities import AttendanceRecord as Record
from app.models.entities import ReportOvertimeRequest as OT
from app.phase6.driver_overtime import cutoff_due, eligible
from app.phase6.overtime_evidence import stale

router = APIRouter()


def overtime(row, item):
    if item and stale(row, item.work_snapshot):
        item = None
    status = "available"
    if item:
        status = "verified" if item.status == "pending" and item.verified_by else item.status
    review = (item.pic_review or {}) if item else {}
    if review.get("state") in ("returned", "waiting"):
        status = review["state"]
    return dict(id=row.id, date=row.attendance_date, status=status,
                reason=review["history"][-1]["reason"] if status == "returned" else None, limit=row.overtime_minutes,
                minutes=item.requested_minutes if item else row.overtime_minutes,
                approved_minutes=item.approved_minutes if item else None)


@router.get("/my-reviews")
async def personal(ctx=context, db=database):
    person, org = await driver(db, ctx)
    records = await db.execute(select(Record, OT).outerjoin(OT, OT.record_id == Record.id).where(
        Record.organization_id == org.id, Record.employee_id == person.id,
        Record.service_line_at_entry == "driver", or_(Record.overtime_minutes > 0, OT.record_id.is_not(None)))
        .order_by(Record.attendance_date.desc()))
    requests = [overtime(row, item) for row, item in records if eligible(row) or (item and not stale(row, item.work_snapshot))]
    if org.driver_outsourcing:
        return dict(overtime=requests, trips=[], outsourcing=True)
    trips = await db.execute(select(DriverTrip, DriverCorrection.id).outerjoin(DriverCorrection,
        (DriverCorrection.trip_id == DriverTrip.id) & DriverCorrection.decision.is_(None)).where(
            DriverTrip.organization_id == org.id, DriverTrip.employee_id == person.id,
            DriverTrip.ended_at.is_not(None)).order_by(DriverTrip.ended_at.desc()))
    return dict(overtime=requests, trips=[dict(values(t), id=t.id, plate=t.route["plate"],
        ended_at=t.ended_at, start_km=t.start_km, pending=bool(key), review=t.review) for t, key in trips])


@router.get("/monitor")
async def monitor(ctx=context, db=database, client_id: UUID | None = None):
    org = await require_enabled(db, ctx.organization_id)
    if not await monitor_enabled(db, ctx, org):
        if ctx.roles == {"supervisor"} or ctx.roles == {"supervisor", "employee"}:
            # Preserve the empty-team response for unassigned supervisors.
            return {
                "clients": [], "other_sos_count": 0, "journeys": [], "temporary": [],
                "kinds": [], "as_of": utcnow(), "sos": [], "contracts": [], "drivers": [],
                "orders": [], "issues": [], "overtime": [], "pending_orders": 0,
            }
        raise ForbiddenError("Akses pengawasan Driver ditolak.")
    scope = await reviewers(db, ctx)
    hr = ctx.user.id in scope.hr
    if not hr and not any(ctx.user.id in group for group in scope.office.values()):
        raise ForbiddenError("Akses pengawasan Driver ditolak.")
    now = utcnow()
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    places = await db.execute(select(Employee, Office).join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
        .join(Office, Office.id == EmployeeOffice.office_id).where(Employee.organization_id == org.id,
        EmployeeOffice.organization_id == org.id, Office.organization_id == org.id,
        Employee.service_line == "driver", Employee.deleted_at.is_(None), Employee.status == "active",
        Employee.employment_status == "active", Office.status == "active", Office.deleted_at.is_(None))
        .order_by(Employee.full_name, EmployeeOffice.is_primary.desc()))
    team, zones, names = {}, {}, {}
    for person, office in places:
        names[person.id] = person.full_name
        if not (hr and org.driver_outsourcing) and not scope.allows(office.id, person.id):
            continue
        zones[office.id] = ZoneInfo(office.timezone)
        member = team.setdefault(person.id, dict(id=person.id, name=person.full_name,
            status="not_started", offices=[], last_location=None))
        member["offices"].append(dict(id=office.id, name=office.name))
    contract = ClientServiceContract
    catalog = select(contract, ClientCompany.name, ClientCompany.status).join(ClientCompany,
        ClientCompany.id == contract.client_company_id).where(contract.organization_id == org.id,
        contract.service_line == "driver", ClientCompany.organization_id == org.id)
    if org.driver_outsourcing:
        catalog = catalog.where(
            contract.status == "active", ClientCompany.status == "active",
            contract.start_date <= today, or_(contract.end_date.is_(None), contract.end_date >= today),
        )
        if not hr:
            catalog = catalog.where(contract.id.in_(
                [UUID(key) for key, supervisor in scope.contracts.items() if supervisor == ctx.user.id]
            ))
    else:
        # A site may have a Driver contract before its first driver arrives.
        # Keep historical options for existing teams and limit new options
        # to active contracts in the reviewer's explicit office scope.
        sites = select(Office.id).where(
            Office.organization_id == org.id, Office.status == "active", Office.deleted_at.is_(None)
        )
        if not hr:
            sites = sites.where(Office.id.in_([
                office for office, users in scope.office.items() if office and ctx.user.id in users
            ]))
        catalog = catalog.where(or_(
            contract.office_id.in_(zones.keys()),
            contract.office_id.in_(sites) & (contract.status == "active")
            & (ClientCompany.status == "active") & (contract.start_date <= today)
            & or_(contract.end_date.is_(None), contract.end_date >= today),
        ))
    clients, contracts, selected = {}, [], {}
    for c, name, status in await db.execute(catalog.order_by(ClientCompany.name, contract.id)):
        clients[c.client_company_id] = name
        if not org.driver_outsourcing and c.office_id not in zones:
            continue  # Filter option only, never expand operational access.
        if client_id and c.client_company_id != client_id:
            continue
        selected[str(c.id)] = c
        if (not org.driver_outsourcing and status == "active" and c.status == "active" and c.start_date <= today
                and (not c.end_date or c.end_date >= today)):
            contracts.append(dict(id=c.id, office_id=c.office_id,
                                  name=" · ".join(filter(None, [name, c.contract_reference]))))
    options = [dict(id=key, name=name) for key, name in clients.items()]
    from app.driver.placements import site_team
    eligible_team = {(p["id"], p["office_id"]): p for p in await site_team(db, org.id, list(zones), today)}
    for member in team.values():
        for site in member["offices"]:
            person = eligible_team.get((member["id"], site["id"]))
            site.update(eligible=bool(person), contract=person["contract"] if person else None)
        if client_id:
            member["offices"] = [site for site in member["offices"] if site["contract"] in selected]
    if client_id:
        team = {key: member for key, member in team.items() if member["offices"]}
    records = await db.execute(select(Record, AttendanceBreak.id).outerjoin(AttendanceBreak,
        (AttendanceBreak.attendance_record_id == Record.id) & (AttendanceBreak.status == "open")).where(
        Record.organization_id == org.id, Record.employee_id.in_(team.keys()), Record.service_line_at_entry == "driver",
        Record.actual_check_in.is_not(None), Record.attendance_status != "rejected",
        or_(Record.attendance_date >= today-timedelta(days=1), Record.actual_check_out.is_(None)))
        .order_by(Record.actual_check_in.desc()))
    from app.driver.outsourcing import running
    current = {}
    for row, pause in records:
        if client_id and (row.policy_snapshot or {}).get("driver_contract") not in selected:
            continue
        if org.driver_outsourcing and not hr and scope.contracts.get((row.policy_snapshot or {}).get("driver_contract")) != ctx.user.id:
            continue
        if row.employee_id in current or row.office_id not in zones or not (hr and org.driver_outsourcing or scope.allows(row.office_id, row.employee_id)):
            continue
        if row.actual_check_out and row.attendance_date != now.astimezone(zones[row.office_id]).date():
            continue
        current[row.employee_id] = row.id
        member = team[row.employee_id]
        member["status"] = "completed" if row.actual_check_out else "break" if pause else "working" if running(row) else "standby"
        member["travel"] = bool((row.driver_activities or {}).get("travel"))
        if row.latitude is not None and row.longitude is not None:
            member["last_location"] = dict(latitude=row.latitude, longitude=row.longitude, at=row.occurred_at)
    events = await db.scalars(select(AttendanceEvent).where(
        AttendanceEvent.organization_id == org.id, AttendanceEvent.attendance_record_id.in_(current.values()),
        AttendanceEvent.event_type.in_(("check_in", "check_out")), AttendanceEvent.latitude.is_not(None),
        AttendanceEvent.longitude.is_not(None)).order_by(AttendanceEvent.event_timestamp))
    for event in events:
        if current.get(event.employee_id) == event.attendance_record_id:
            team[event.employee_id]["last_location"] = dict(latitude=event.latitude, longitude=event.longitude,
                                                           at=event.event_timestamp)
    orders = await db.scalars(select(DriverOrder).where(DriverOrder.organization_id == org.id,
        DriverOrder.status.in_(("pending", "accepted", "rejected", "reassign"))).order_by(DriverOrder.created_at))
    queue = [dict(id=o.id, driver=names.get(o.employee_id), destination=o.route["destination"],
                  office_id=o.office_id, contract=o.contract_id, employee_id=o.employee_id, status=o.status, reason=o.history[-1].get("reason"))
             for o in orders if (not client_id or str(o.contract_id) in selected) and scope.allows(o.office_id, o.employee_id)]
    trips = await db.execute(select(DriverTrip, DriverCorrection).outerjoin(DriverCorrection,
        (DriverCorrection.trip_id == DriverTrip.id) & DriverCorrection.decision.is_(None)).where(
        DriverTrip.organization_id == org.id, or_(DriverTrip.attendance_id.in_(current.values()),
        DriverTrip.ended_at.is_(None), DriverCorrection.id.is_not(None),
        cast(DriverTrip.flags, String) != "[]")).order_by(DriverTrip.started_at))
    issues = []
    journeys = []
    for t, correction in ([] if org.driver_outsourcing else trips):
        if client_id and str(t.contract_id) not in selected:
            continue
        if not scope.allows(t.office_id, t.employee_id):
            continue
        if t.attendance_id in current.values() or not t.ended_at:
            journeys.append(dict(id=t.id, driver=names.get(t.employee_id), destination=t.route["destination"],
                                purpose=t.route["purpose"], instructed_by=t.route.get("instructed_by"),
                                plate=t.route["plate"], status=t.status, started_at=t.started_at))
        if t.employee_id in team and (not t.ended_at or current.get(t.employee_id) == t.attendance_id):
            member = team[t.employee_id]
            if not t.ended_at:
                member["status"] = t.status
            point = next(e for e in reversed(t.events) if "captured_at" in e)
            stamp = datetime.fromisoformat(point["captured_at"])
            if not member["last_location"] or stamp >= member["last_location"]["at"]:
                member["last_location"] = dict(latitude=point["latitude"], longitude=point["longitude"], at=stamp)
        if correction or t.flags and not (t.review or {}).get("exception"):
            issues.append(dict(values(t), id=t.id, driver=names.get(t.employee_id), plate=t.route["plate"],
                start_km=t.start_km, flags=t.flags, ended_at=t.ended_at, started_at=t.started_at,
                reason=t.events[-1].get("reason") or t.events[0].get("reason"),
                correction=dict(id=correction.id, proposed=correction.proposed, reason=correction.reason)
                if correction else None))
    items = await db.execute(select(Record, OT, Employee.full_name).join(OT, OT.record_id == Record.id)
        .join(Employee, Employee.id == Record.employee_id).where(Record.organization_id == org.id,
        Employee.organization_id == org.id, Record.service_line_at_entry == "driver", OT.status == "pending"))
    pending = []
    for row, item, name in items:
        if stale(row, item.work_snapshot):
            continue
        if client_id and (row.policy_snapshot or {}).get("driver_contract") not in selected:
            continue
        if ctx.user.id in (item.requested_by, scope.owners.get(row.employee_id), item.verified_by):
            continue
        origin = (row.policy_snapshot or {}).get("driver_contract")
        if (item.pic_review or {}).get("state") == "waiting":
            if hr and origin in selected and cutoff_due(selected[origin], row, today):
                pending.append(dict(overtime(row, item), driver=name, action="cutoff_review",
                                    evidence=item.pic_review["history"][-1].get("reason"),
                                    check_in=row.actual_check_in, check_out=row.actual_check_out))
            continue
        recipients, _ = scope.recipients(row.office_id, row.employee_id, origin)
        if (hr if item.verified_by else ctx.user.id in recipients):
            pending.append(dict(overtime(row, item), driver=name, action="approve" if item.verified_by else "verify"))
    alerts = await db.scalars(select(DriverAlert).where(DriverAlert.organization_id == org.id,
        DriverAlert.status != "resolved").order_by(DriverAlert.created_at.desc()))
    scoped_alerts = [a for a in alerts if scope.allows(a.office_id, a.employee_id)]
    sos = [show(a) for a in scoped_alerts]
    all_alerts = len(sos)
    if client_id:
        sos = [show(a) for a in scoped_alerts
               if eligible_team.get((a.employee_id, a.office_id), {}).get("contract") in selected]
    filters = dict(clients=options, other_sos_count=all_alerts - len(sos))
    offline = await db.scalars(select(DriverPermit).where(DriverPermit.organization_id == org.id,
        DriverPermit.state.in_(("driving", "waiting"))))
    for permit in offline:
        if client_id and current.get(permit.employee_id) != permit.attendance_id:
            continue
        if permit.employee_id in team and scope.allows(UUID(permit.terms["office"]), permit.employee_id):
            member = team[permit.employee_id]
            member["offline_permit_id"] = permit.id
            member["status"] = permit.state
            point = permit.events[-1]
            member["last_location"] = {**{k: point[k] for k in ("latitude", "longitude")}, "at":point["captured_at"]}
    temporary = []
    for vehicle in await db.scalars(select(DriverVehicle).where(DriverVehicle.organization_id == org.id,
            DriverVehicle.status == "temporary")):
        details = vehicle.details
        if details.get("requested_for") and not details.get("approved_for"):
            owner = UUID(details["employee"])
            if owner in current and str(current[owner]) == details["requested_for"] and scope.allows(vehicle.office_id, owner):
                temporary.append(dict(id=vehicle.id, plate=vehicle.plate, model=details["model"], driver=names[owner]))
    if org.driver_outsourcing:
        for member in team.values():
            member["offices"] = [s for s in member["offices"] if s["contract"]]
            member["last_location"] = None
        return dict(**filters, outsourcing=True, journeys=[], temporary=[], kinds=[], as_of=now, sos=sos,
                    contracts=[], drivers=[m for m in team.values() if m["offices"]],
                    orders=[], issues=[], overtime=pending, pending_orders=0)
    return dict(**filters, journeys=journeys, temporary=temporary, kinds=list((org.driver_settings or {}).get("accepted_classes", {})), as_of=now, sos=sos, contracts=contracts, drivers=list(team.values()), orders=queue, issues=issues, overtime=pending,
                pending_orders=sum(o["status"] == "pending" for o in queue))
