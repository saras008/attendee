"""Retry-safe contract operations. A missing check-in is never proof of absence."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.exceptions import ConflictError
from app.driver.files import period, snapshot, uncovered_start
from app.driver.outsourcing import is_cutoff
from app.driver.placements import contracts, site_team
from app.driver.portal import main_users
from app.driver.schedule import published
from app.driver.scope import for_organization
from app.models.entities import (AttendanceRecord as Record, ClientServiceContract as Contract,
    DriverFile, EmployeeDailyShift as Daily, LeaveAbsence, Office, PolicyNotice,
    RosterAssignment as Duty, Shift)


async def notify(db, org, recipients, event, message):
    for user in recipients - {None}:
        await db.execute(insert(PolicyNotice).values(organization_id=org.id,
            user_id=user,event=event,message=message,email_pending=False,push_pending=True
        ).on_conflict_do_nothing(constraint="uq_policy_notice"))


async def reminders(db, org, now, scope):
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    first, last = today-timedelta(days=2), today+timedelta(days=1)
    roster = await db.execute(select(Duty).where(Duty.organization_id==org.id,
        Duty.service_line=="driver",Duty.status.in_(("assigned","missed")),
        Duty.duty_date.between(first,last),Duty.attendance_record_id.is_(None)))
    shifts = {(r.employee_id,r.office_id,r.duty_date,r.id): r.planned_start for r in roster.scalars()}
    cells = await db.execute(published(org.id,first,last))
    roster_days = {key[:3] for key in shifts}
    for cell, shift, zone in cells:
        key = (cell.employee_id,shift.office_id,cell.work_date)
        if key not in roster_days:
            shifts[(*key,None)] = datetime.combine(cell.work_date,shift.start_time,ZoneInfo(zone))
    due = {k:v for k,v in shifts.items() if timedelta(minutes=15)<=now-v<timedelta(days=1)}
    if not due:
        return
    employees = {k[0] for k in due}
    seen = set(await db.execute(select(Record.employee_id,Record.office_id,Record.attendance_date,
        Record.roster_assignment_id).where(Record.organization_id==org.id,
        Record.employee_id.in_(employees), Record.attendance_date.between(first,last),
        Record.service_line_at_entry=="driver",Record.actual_check_in.is_not(None),
        Record.attendance_status.not_in(("cancelled","rejected")))))
    leave = await db.scalars(select(LeaveAbsence).where(LeaveAbsence.organization_id==org.id,
        LeaveAbsence.employee_id.in_(employees),LeaveAbsence.status.in_(("approved","pending")),
        LeaveAbsence.start_date<=last,LeaveAbsence.end_date>=first))
    away = {(r.employee_id,d) for r in leave for d in {k[2] for k in due} if r.start_date<=d<=r.end_date}
    team = {}
    for d in {k[2] for k in due}:
        for member in await site_team(db,org.id,{k[1] for k in due},d):
            team[member["id"],member["office_id"],d] = member
    for key,start in due.items():
        employee, office, day, duty = key
        member = team.get(key[:3])
        if not member or key in seen or (employee,day) in away:
            continue
        if (employee,office,day,None) in seen:
            continue
        event = f"driver-in:{duty or employee}:{day}:{office}"
        delay = (now-start).total_seconds()/60
        await notify(db,org,{scope.owners.get(employee)},event+":15",
            "Absen masuk belum tercatat. Periksa jadwal dan sinkronisasi perangkat.")
        if delay>=30:
            recipients,_ = scope.recipients(office,employee,member["contract"])
            await notify(db,org,recipients,event+":30",
                f"Periksa absen masuk {member['name']} pada {day} dan kemungkinan bukti luring.")
        if delay>=60:
            recipients = scope.hr
            if day==today:
                recipients = recipients | await main_users(db,org.id,str(member["client"]),office)
            await notify(db,org,recipients,event+":60",
                "Kehadiran Driver belum terkonfirmasi setelah satu jam. Koordinasikan kebutuhan pengganti.")


def due_dates(c,today):
    for offset in range(1,36):
        day = today - timedelta(days=offset)
        if day < c.start_date:
            break
        if c.end_date and day>c.end_date:
            continue
        if is_cutoff(c, day):
            yield period(c, day), day


async def generate(db,org,now,scope):
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    for c in await db.scalars(contracts(org.id).where(Contract.start_date<today)):
        for start,end in sorted(due_dates(c,today)):
            if not await db.scalar(select(Contract.id).where(Contract.id==c.id,
                Contract.organization_id==org.id).with_for_update(skip_locked=True)):
                continue
            start = await uncovered_start(db, c, start, end)
            if await db.scalar(select(DriverFile.id).where(DriverFile.organization_id==org.id,
                DriverFile.contract_id==c.id,DriverFile.kind=="timesheet",
                DriverFile.data["start"].as_string()<=str(end),
                DriverFile.data["end"].as_string()>=str(start)).limit(1)):
                continue
            try:
                data = await snapshot(db,c,start,end)
            except ConflictError:
                await notify(db,org,scope.hr,f"driver-draft-blocked:{c.id}:{end}",
                    f"Rekap Driver hingga {end} belum dapat dibuat. Periksa data kehadiran dan lembur.")
                continue
            db.add(DriverFile(organization_id=org.id,contract_id=c.id,kind="timesheet",
                state="draft",data=data,history=[dict(action="automatic",user="system",
                at=now.isoformat(),note="Draf otomatis setelah cutoff")]))
            await db.flush()
            await notify(db,org,scope.hr | {scope.contracts.get(str(c.id))},
                f"driver-draft:{c.id}:{end}",f"Rekap Driver hingga {end} tersedia untuk pemeriksaan.")


async def process(db,org,now):
    scope = await for_organization(db,org.id)
    await reminders(db,org,now,scope)
    await generate(db,org,now,scope)
