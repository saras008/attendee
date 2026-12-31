"""Office reconciliation. Only source references and reasons leave the service."""

from collections import Counter

from sqlalchemy import select

from app.attendance.services.sync_queue import unresolved_duties
from app.biometrics.services._common import utcnow
from app.models.entities import (
    AttendanceClarification,
    DriverCorrection,
    DriverTrip,
    LeaveAbsence,
    PhotoReview,
)
from app.models.entities import AttendanceCorrectionRequest as Correction
from app.models.entities import AttendanceRecord as A
from app.models.entities import BkoAssignment as B
from app.models.entities import ReportOvertimeRequest as OT
from app.models.entities import RosterAssignment as R
from app.phase6.overtime_evidence import overlap_exists, stale

ALL = ("rekap", "payroll", "billing")
COST = ("payroll", "billing")
ACTIVE = ("assigned", "checked_in", "checked_out", "completed", "missed")


async def differences(db, office, start, end):
    org, site = office.organization_id, office.id
    period = (
        A.organization_id == org,
        A.office_id == site,
        A.attendance_date.between(start, end),
        A.attendance_status.notin_(("rejected", "cancelled")),
    )
    duties = (
        R.organization_id == org,
        R.office_id == site,
        R.duty_date.between(start, end),
        R.status.in_(ACTIVE),
    )
    issues = []

    def add(day, message, record=None, targets=ALL):
        issues.append(
            {
                "day": day.isoformat(),
                "record_id": str(record) if record else None,
                "message": message,
                "targets": list(targets),
            }
        )

    rows = (
        await db.execute(
            select(
                A.id,
                A.employee_id,
                A.attendance_date,
                A.roster_assignment_id,
                A.actual_check_in,
                A.actual_check_out,
                A.actual_work_minutes,
                A.applied_break_minutes,
                A.assignment_review_required,
                A.attendance_status,
                A.approval_status,
                A.overtime_minutes, A.office_id, A.target_work_minutes, A.service_line_at_entry,
                A.scheduled_check_in, A.scheduled_check_out, OT.work_snapshot,
                overlap_exists().label("overlap"),
                OT.status,
                OT.approved_minutes,
                select(Correction.id)
                .where(
                    Correction.organization_id == org,
                    Correction.employee_id == A.employee_id,
                    Correction.attendance_record_id == A.id,
                    Correction.approval_status == "pending",
                )
                .exists()
                .label("correction"),
                select(DriverCorrection.id)
                .join(DriverTrip, DriverTrip.id == DriverCorrection.trip_id)
                .where(
                    DriverTrip.organization_id == org,
                    DriverTrip.employee_id == A.employee_id,
                    DriverTrip.attendance_id == A.id,
                    DriverCorrection.decision.is_(None),
                )
                .exists()
                .label("driver"),
                select(LeaveAbsence.id)
                .where(
                    LeaveAbsence.organization_id == org,
                    LeaveAbsence.employee_id == A.employee_id,
                    LeaveAbsence.status == "approved",
                    A.attendance_date.between(LeaveAbsence.start_date, LeaveAbsence.end_date),
                )
                .exists()
                .label("leave"),
                select(PhotoReview.id)
                .where(
                    PhotoReview.organization_id == org,
                    PhotoReview.employee_id == A.employee_id,
                    PhotoReview.record_id == A.id,
                    PhotoReview.status.in_(("hr", "supervisor")),
                )
                .exists()
                .label("proof"),
            )
            .outerjoin(OT, OT.record_id == A.id)
            .where(*period)
        )
    ).all()

    roster = (
        await db.execute(
            select(
                R.id,
                R.employee_id,
                R.duty_date,
                R.attendance_record_id,
                R.bko_assignment_id,
                R.status,
            ).where(*duties)
        )
    ).all()
    by_id = {d.id: d for d in roster}
    linked = {d.attendance_record_id: d.id for d in roster if d.attendance_record_id}
    counts = Counter(a.roster_assignment_id or linked.get(a.id) for a in rows)
    records = {a.id: a for a in rows}
    for a in rows:
        day, key = a.attendance_date, a.id
        duty = a.roster_assignment_id or linked.get(key)
        if duty:
            d = by_id.get(duty)
            if (
                not d
                or d.employee_id != a.employee_id
                or d.duty_date != day
                or d.attendance_record_id not in (None, key)
            ):
                add(day, "Catatan tidak cocok dengan penugasan", key)
            if counts[duty] > 1:
                add(day, "Catatan ganda pada penugasan", key)
        elif a.actual_check_in:
            add(day, "Periksa dasar jadwal tanpa tautan roster", key, ())
        if a.actual_check_in and not a.actual_check_out:
            add(day, "Absen pulang belum lengkap", key)
        if a.actual_check_out and not a.actual_check_in:
            add(day, "Absen masuk belum lengkap", key)
        if (
            a.assignment_review_required
            or a.attendance_status == "pending_review"
            or a.approval_status == "pending"
        ):
            add(day, "Absensi atau penugasan perlu ditinjau", key)
        if a.correction:
            add(day, "Koreksi belum diputuskan", key)
        if a.driver:
            add(day, "Koreksi perjalanan Driver belum diputuskan", key)
        if a.leave and a.actual_check_in:
            add(day, "Kehadiran bersamaan dengan izin disetujui", key)
        if a.proof:
            add(day, "Bukti belum ditinjau", key)
        if a.overlap:
            add(day, "Waktu kerja tumpang tindih dengan penugasan lain", key)
        if a.status == "pending":
            add(day, "Lembur belum diputuskan", key, COST)
        if a.status == "approved" and (
            a.approved_minutes is None or a.approved_minutes > a.overtime_minutes or stale(a, a.work_snapshot)
        ):
            add(day, "Lembur perlu diperiksa kembali", key, COST)
        if a.actual_check_in and a.actual_check_out:
            elapsed = int((a.actual_check_out - a.actual_check_in).total_seconds() // 60)
            if (
                elapsed < 0
                or a.actual_work_minutes < 0
                or a.actual_work_minutes > elapsed
                or (
                    a.applied_break_minutes is not None
                    and elapsed - a.applied_break_minutes != a.actual_work_minutes
                )
            ):
                add(day, "Durasi kerja tidak sesuai waktu dan istirahat", key, COST)

    from app.attendance.clarification_api import set_scope

    await set_scope(db, org)
    for day, key in await db.execute(
        select(AttendanceClarification.duty_date, AttendanceClarification.record_id).where(
            AttendanceClarification.organization_id == org,
            AttendanceClarification.office_id == site,
            AttendanceClarification.duty_date.between(start, end),
            AttendanceClarification.status.in_(("pending", "revision_requested")),
        )
    ):
        add(day, "Klarifikasi belum diputuskan", key if key in records else None)
    for day in await db.scalars(
        select(R.duty_date)
        .join(PhotoReview, PhotoReview.assignment_id == R.id)
        .where(
            *duties,
            PhotoReview.employee_id == R.employee_id,
            PhotoReview.organization_id == org,
            PhotoReview.record_id.is_(None),
            PhotoReview.status.in_(("supervisor", "hr")),
        )
    ):
        add(day, "Bukti penugasan belum ditinjau")
    waiting = await unresolved_duties(db, list(by_id), utcnow())
    for d in roster:
        row = records.get(d.attendance_record_id)
        if (
            d.attendance_record_id
            and (
                not row
                or row.employee_id != d.employee_id
                or row.attendance_date != d.duty_date
                or row.roster_assignment_id not in (None, d.id)
            )
        ) or (
            d.status in ("checked_in", "checked_out", "completed") and not row and not counts[d.id]
        ):
            add(d.duty_date, "Penugasan tanpa catatan yang sesuai")
        if d.id in waiting:
            add(d.duty_date, "Sinkronisasi belum selesai")
    other = R.__table__.alias()
    for day in await db.scalars(
        select(R.duty_date)
        .join(
            other,
            (other.c.employee_id == R.employee_id)
            & (other.c.organization_id == org)
            & (other.c.id != R.id)
            & other.c.status.in_(ACTIVE)
            & (other.c.planned_start < R.planned_end)
            & (other.c.planned_end > R.planned_start),
        )
        .where(*duties)
        .distinct()
    ):
        add(day, "Jadwal personel tumpang tindih")
    bkos = {
        b.id: b
        for b in await db.scalars(
            select(B).where(
                B.organization_id == org,
                B.office_id == site,
                B.duty_date.between(start, end),
                B.status != "cancelled",
            )
        )
    }
    mapped = set()
    for d in roster:
        if d.bko_assignment_id:
            b = bkos.get(d.bko_assignment_id)
            if not b or b.replacement_employee_id != d.employee_id or b.duty_date != d.duty_date:
                add(d.duty_date, "Penugasan BKO tidak sesuai", None, COST)
            else:
                mapped.add(b.id)
    for b in bkos.values():
        if b.id not in mapped:
            add(b.duty_date, "BKO belum dipetakan", None, COST)
        elif not (b.metadata_json or {}).get("confirmed_at"):
            add(b.duty_date, "BKO belum dikonfirmasi", None, COST)
    return sorted(issues, key=lambda i: (i["day"], i["message"], i["record_id"] or ""))
