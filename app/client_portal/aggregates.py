"""Fail closed for duties that cannot be attributed to a single customer."""

from collections import defaultdict

from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.orm import aliased

from app.models.entities import AttendanceRecord as Attendance
from app.models.entities import BkoAssignment
from app.models.entities import ClientServiceContract as Contract
from app.models.entities import RosterAssignment as Duty
from app.models.site_performance import WorkOutput


def owned_day(company, today, office, line, day):
    contract = aliased(Contract)
    matching = select(contract.id).where(
        contract.organization_id == company.organization_id,
        contract.office_id == office,
        contract.service_line == line,
        contract.start_date <= day,
        or_(contract.end_date.is_(None), contract.end_date >= day),
    )
    return and_(
        day <= today,
        matching.where(
            contract.client_company_id == company.id,
            contract.status == "active",
            or_(contract.end_date.is_(None), contract.end_date >= today),
        ).exists(),
        ~matching.where(contract.client_company_id != company.id).exists(),
    )


async def live_metrics(db, company, day_at, now, offices, services, metrics):
    from app.phase6.dashboard_summary import site_run_stats

    pairs = [(office, line) for office, lines in services.items() for line in lines]
    present = (
        select(Attendance.id)
        .where(
            Attendance.organization_id == Duty.organization_id,
            Attendance.office_id == Duty.office_id,
            Attendance.employee_id == Duty.employee_id,
            Attendance.attendance_date == Duty.duty_date,
            or_(
                Attendance.service_line_at_entry.is_(None),
                Attendance.service_line_at_entry == Duty.service_line,
            ),
            or_(
                Attendance.id == Duty.attendance_record_id,
                Attendance.roster_assignment_id == Duty.id,
            ),
            Attendance.actual_check_in <= now,
            Attendance.actual_check_out.is_(None),
            Attendance.assignment_review_required.is_(False),
            Attendance.attendance_status.in_(("present", "late")),
            Attendance.approval_status.not_in(("pending", "rejected")),
        )
        .exists()
    )
    query = (
        select(
            Duty.office_id,
            Duty.service_line,
            Duty.shift_id,
            Duty.post_id,
            Duty.employee_id,
            Duty.planned_start,
            present,
            BkoAssignment.id,
            BkoAssignment.replaces_employee_id,
        )
        .outerjoin(
            BkoAssignment,
            and_(
                BkoAssignment.id == Duty.bko_assignment_id,
                BkoAssignment.replacement_employee_id == Duty.employee_id,
                BkoAssignment.organization_id == Duty.organization_id,
                BkoAssignment.office_id == Duty.office_id,
                BkoAssignment.status == "active",
            ),
        )
        .where(
            Duty.organization_id == company.organization_id,
            tuple_(Duty.office_id, Duty.service_line).in_(pairs),
            Duty.status.in_(("assigned", "checked_in")),
            Duty.planned_start <= now,
            Duty.planned_end > now,
            owned_day(
                company, day_at(Duty.office_id), Duty.office_id, Duty.service_line, Duty.duty_date
            ),
        )
    )
    groups = defaultdict(list)
    for site, line, shift, post, employee, start, checked_in, bko, replaced in await db.execute(
        query
    ):
        groups[site, line].append(
            {
                "service_line": line,
                "shift_id": shift,
                "destination_id": post,
                "employee_id": employee,
                "starts_at": start,
                "grace_minutes": 0,
                "status": "present" if checked_in else "not_checked_in",
                "additional_bko": bool(bko and not replaced),
                "replacement_bko": bool(replaced),
            }
        )
    for site, line in pairs:
        result = site_run_stats(groups[site, line], offices[site].scheduling_policy, now)
        metric = metrics[line]
        for key in ("need", "filled", "shortfall", "replacement_bko"):
            metric[key] = metric.get(key, 0) + result[key]
        if result["need"] and result["basis"] != "staffing_target":
            metric["estimated"] = True
    if "manpower" in metrics:
        today = day_at(WorkOutput.office_id)
        query = (
            select(func.count(WorkOutput.id))
            .join(Contract, Contract.id == WorkOutput.contract_id)
            .where(
                WorkOutput.organization_id == company.organization_id,
                WorkOutput.office_id == Contract.office_id,
                WorkOutput.duty_date == today,
                WorkOutput.rejected.is_not(None),
                Contract.organization_id == company.organization_id,
                Contract.client_company_id == company.id,
                Contract.office_id.in_([site for site, line in pairs if line == "manpower"]),
                Contract.service_line == "manpower",
                Contract.status == "active",
                Contract.start_date <= today,
                or_(Contract.end_date.is_(None), Contract.end_date >= today),
            )
        )
        metrics["manpower"]["verified_outputs"] = await db.scalar(query)
