"""Bulk-loaded scheduling checks shared by draft, simulation and publication."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select

from app.core.exceptions import ConflictError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import (
    DriverLicense,
    Employee,
    EmployeeQualification,
    Office,
    PlacementChange,
    QualificationRule,
    RosterAssignment,
    Shift,
    ShiftScheduleWeek,
)
from app.schedules.matrix_schemas import SchedulingPolicy
from app.services.qualifications import valid


@dataclass(frozen=True)
class Window:
    day: date
    site: UUID
    start: datetime
    end: datetime
    minutes: int
    template: UUID | None


@dataclass
class Constraints:
    office: Office
    policy: SchedulingPolicy
    templates: dict
    cells: dict
    leave: set
    people: dict
    credentials: dict
    required: dict
    rosters: dict
    transfers: dict

    def require_qualified(self, person, day, post_id=None):
        service = self.people[person]
        required = self.required.get((service, None), set()) | self.required.get(
            (service, post_id), set()
        )
        if required and required - {
            item["code"] for item in self.credentials.get(person, ()) if valid(item, day)
        }:
            raise ConflictError("Kompetensi wajib belum terpenuhi pada tanggal tugas.")

    def validate(self, changes):
        from app.schedules.services.shift_matrix_service import _paid_minutes, _window

        zone = local_zone(self.office.timezone)
        affected = {person for person, _ in changes}
        if not affected.issubset(self.people):
            raise ConflictError("Penempatan atau status personel berubah.")
        by_person = defaultdict(list)
        for (person, day), ids in (self.cells | changes).items():
            if person not in affected or not ids:
                continue
            edited = (person, day) in changes
            if edited:
                if (person, day) in self.leave:
                    raise ValidationError("Tanggal ini memiliki izin atau cuti yang disetujui.")
                self.require_qualified(person, day)
            for sid in ids:
                shift = self.templates.get(sid)
                if not shift or (edited and shift.status != "active"):
                    raise ValidationError("Pilih template aktif lokasi penugasan.")
                start, end = _window(day, shift, zone)
                if edited and person in self.transfers and start >= self.transfers[person]:
                    raise ConflictError("Penempatan akan berubah sebelum penugasan.")
                by_person[person].append(
                    Window(day, self.office.id, start, end, _paid_minutes(shift), sid)
                )
        for person, windows in by_person.items():
            days = {
                day for employee, day in changes if employee == person and changes[employee, day]
            }
            if not days:
                continue
            extras = []
            for roster in self.rosters.get(person, ()):
                # The same post duty within a matrix shift is not a second work period.
                covered = roster.office_id == self.office.id and any(
                    w.day == roster.duty_date
                    and roster.shift_id in (None, w.template)
                    and w.start <= roster.planned_start
                    and w.end >= roster.planned_end
                    for w in windows
                )
                if covered:
                    if roster.duty_date in days:
                        self.require_qualified(person, roster.duty_date, roster.post_id)
                    continue
                extras.append(
                    Window(
                        roster.duty_date,
                        roster.office_id,
                        roster.planned_start,
                        roster.planned_end,
                        int((roster.planned_end - roster.planned_start).total_seconds() // 60),
                        roster.shift_id,
                    )
                )
            self.check_windows(windows + extras, days)

    def check_windows(self, windows, days):
        totals = defaultdict(int)
        ordered = sorted(windows, key=lambda w: w.start)
        for index, window in enumerate(ordered):
            if window.day in days:
                totals[window.day] += window.minutes
            for later in ordered[index + 1 :]:
                if window.day not in days and later.day not in days:
                    continue
                gap = later.start - window.end
                if gap < timedelta(0):
                    raise ValidationError(
                        "Penugasan bertumpuk. Periksa shift dan roster lintas hari."
                    )
                travel = self.policy.travel_minutes if later.site != window.site else 0
                rest = self.policy.minimum_rest_minutes if later.day != window.day else 0
                if gap < timedelta(minutes=travel):
                    raise ValidationError("Waktu perjalanan antarlokasi tidak mencukupi.")
                if gap < timedelta(minutes=rest + travel):
                    raise ValidationError("Waktu istirahat antartanggal tugas tidak mencukupi.")
        if any(minutes > self.policy.max_daily_minutes for minutes in totals.values()):
            raise ValidationError("Total jam penugasan melebihi batas harian lokasi.")


async def load_constraints(db, office, scope, start, end, *, published_only=False):
    from app.schedules.services import shift_matrix_service as matrix

    org, site = office.organization_id, office.id
    people = dict(
        (
            await db.execute(
                select(Employee.id, Employee.service_line).where(
                    Employee.id.in_(select(scope.c.id)),
                    Employee.organization_id == org,
                    Employee.status == "active",
                    Employee.deleted_at.is_(None),
                    matrix._primary_office() == site,
                )
            )
        ).all()
    )
    first, last = start - timedelta(days=3), end + timedelta(days=3)
    cells = await matrix._saved_cells(db, office, scope, first, last)
    if not published_only:
        weeks = await db.scalars(
            select(ShiftScheduleWeek).where(
                ShiftScheduleWeek.organization_id == org,
                ShiftScheduleWeek.office_id == site,
                ShiftScheduleWeek.week_start.between(first - timedelta(days=first.weekday()), last),
            )
        )
        for week in weeks:
            cells.update(
                {
                    key: ids
                    for key, ids in matrix._draft_cells(week).items()
                    if key[0] in people and first <= key[1] <= last
                }
            )
    templates = {
        row.id: row
        for row in await db.scalars(
            select(Shift)
            .where(
                Shift.organization_id == org,
                Shift.office_id == site,
            )
            .order_by(Shift.id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    }
    leave = await matrix._leave_days(db, scope, start, end)
    required = defaultdict(set)
    for rule in await db.scalars(
        select(QualificationRule).where(
            QualificationRule.organization_id == org,
            QualificationRule.mandatory,
            or_(QualificationRule.office_id.is_(None), QualificationRule.office_id == site),
        )
    ):
        required[rule.service_line, rule.post_id].add(rule.code)
    credentials = defaultdict(list)
    if required:
        for item in await db.scalars(
            select(EmployeeQualification).where(
                EmployeeQualification.organization_id == org,
                EmployeeQualification.employee_id.in_(people.keys()),
                EmployeeQualification.revoked_at.is_(None),
            )
        ):
            credentials[item.employee_id].append(
                {"code": item.code, "valid_from": item.valid_from, "expires_on": item.expires_on}
            )
        for person, expiry in await db.execute(
            select(DriverLicense.employee_id, DriverLicense.expires_on).where(
                DriverLicense.organization_id == org,
                DriverLicense.employee_id.in_(people.keys()),
            )
        ):
            if expiry:
                credentials[person].append(
                    {"code": "SIM", "valid_from": None, "expires_on": expiry}
                )
    rosters = defaultdict(list)
    for row in await db.scalars(
        select(RosterAssignment).where(
            RosterAssignment.organization_id == org,
            RosterAssignment.employee_id.in_(people.keys()),
            RosterAssignment.duty_date.between(first, last),
            RosterAssignment.status.notin_(("cancelled", "replaced")),
        )
    ):
        rosters[row.employee_id].append(row)
    transfers = dict(
        (
            await db.execute(
                select(PlacementChange.employee_id, PlacementChange.effective_at).where(
                    PlacementChange.organization_id == org,
                    PlacementChange.employee_id.in_(people.keys()),
                    PlacementChange.state == "scheduled",
                    PlacementChange.target_id != site,
                )
            )
        ).all()
    )
    return Constraints(
        office,
        SchedulingPolicy.model_validate(office.scheduling_policy),
        templates,
        cells,
        leave,
        people,
        credentials,
        required,
        rosters,
        transfers,
    )
