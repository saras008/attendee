"""Driver verification keeps the request pending and the payroll period open."""
from sqlalchemy import select

from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import require_enabled
from app.driver.scope import reviewers
from app.models.entities import AttendanceRecord, PolicyNotice, ReportOvertimeRequest
from app.phase6.overtime_evidence import final_work, overlap_exists, snapshot, stale
from app.phase6.periods import require_open
from app.services.audit_service import log_audit


def eligible(row):
    return final_work(row) and row.attendance_status in ("present", "late") and row.overtime_minutes > 0


def payable(row, item):
    return bool(item and item.status == "approved" and final_work(row)
                and not stale(row, item.work_snapshot)
                and 0 < (item.approved_minutes or 0) <= min(item.requested_minutes, row.overtime_minutes))


def cutoff_due(contract, row, today):
    from datetime import timedelta
    from app.driver.outsourcing import is_cutoff

    day = row.attendance_date
    while day <= today:
        if is_cutoff(contract, day):
            return True
        day += timedelta(days=1)
    return False


async def act(db, ctx, record_id, payload, request):
    org = await require_enabled(db, ctx.organization_id)
    scope = await reviewers(db, ctx)
    row = await db.scalar(select(AttendanceRecord).where(
        AttendanceRecord.id == record_id, AttendanceRecord.organization_id == ctx.organization_id,
        AttendanceRecord.service_line_at_entry == "driver").with_for_update())
    if not row:
        raise ForbiddenError("Absensi Driver tidak tersedia.")
    owner = scope.owners.get(row.employee_id)
    item = await db.get(ReportOvertimeRequest, record_id)
    action, minutes = payload.action, payload.minutes
    recipients, route = scope.recipients(row.office_id, row.employee_id, (row.policy_snapshot or {}).get("driver_contract"))
    previous = None
    if action == "request":
        if owner != ctx.user.id or row.employee_id != ctx.employee_id:
            raise ForbiddenError("Ajukan lembur untuk absensi sendiri.")
        if item and stale(row, item.work_snapshot):
            previous = {"requested": item.requested_minutes, "approved": item.approved_minutes,
                        "snapshot": item.work_snapshot, "status": item.status, "requester": str(item.requested_by),
                        "verifier": str(item.verified_by), "reviewer": str(item.decided_by)}
            item.verified_by = item.verified_at = item.decided_by = item.decided_at = None
            item.approved_minutes = None
        elif item and (item.pic_review or {}).get("state") != "returned":
            raise ConflictError("Lembur sudah diajukan.")
        if (row.policy_snapshot or {}).get("driver_outsourcing") and not payload.reason.strip():
            raise ValidationError("Isi alasan kerja lembur.")
        item = item or ReportOvertimeRequest(record_id=row.id, requested_by=ctx.user.id)
        item.requested_minutes, item.status, item.requested_at = minutes, "pending", utcnow()
        item.requested_by = ctx.user.id
        item.work_snapshot = snapshot(row)
        db.add(item)
        message = "Pengajuan lembur Driver menunggu verifikasi."
        if client := (row.policy_snapshot or {}).get("driver_client"):
            from app.driver.portal import main_users
            recipients = await main_users(db, row.organization_id, client, row.office_id)
            route = "pic"
            message = "Lembur Driver menunggu konfirmasi PIC Utama."
            history = (item.pic_review or {}).get("history", [])
            item.pic_review = dict(state="waiting", history=[*history, dict(minutes=minutes, reason=payload.reason.strip(),
                at=item.requested_at.isoformat(), user=str(ctx.user.id), state="requested")])
    elif action == "cutoff_review":
        from zoneinfo import ZoneInfo
        from app.models.entities import ClientServiceContract as Contract

        if ctx.user.id not in scope.hr or ctx.user.id in (owner, getattr(item, "requested_by", None)) or ctx.employee_id == row.employee_id:
            raise ForbiddenError("Tinjauan cutoff memerlukan HR independen.")
        review = (item.pic_review or {}) if item else {}
        if not item or item.status != "pending" or review.get("state") != "waiting" or item.verified_by:
            raise ConflictError("Tidak ada konfirmasi PIC yang tertunda.")
        if not payload.reason.strip() or minutes != item.requested_minutes:
            raise ValidationError("Catat bukti pemeriksaan tanpa mengubah menit pengajuan.")
        contract = await db.scalar(select(Contract).where(
            Contract.id == row.policy_snapshot["driver_contract"], Contract.organization_id == org.id,
            Contract.office_id == row.office_id, Contract.service_line == "driver"))
        if not contract or not cutoff_due(contract, row, utcnow().astimezone(ZoneInfo(org.timezone)).date()):
            raise ConflictError("Cutoff kontrak belum tiba.")
        entry = dict(state="hr_reviewed", user=str(ctx.user.id), at=utcnow().isoformat(),
                     reason=payload.reason.strip())
        item.pic_review = dict(state="hr_reviewed", history=[*review["history"], entry])
        message = "Bukti lembur ditinjau HR saat cutoff. Verifikasi supervisor diperlukan."
    else:
        if (row.policy_snapshot or {}).get("driver_client") and (item is None or (item.pic_review or {}).get("state") not in ("confirmed", "hr_reviewed")):
            raise ConflictError("Menunggu konfirmasi PIC Utama.")
        if not item or item.status != "pending":
            raise ConflictError("Tidak ada pengajuan aktif.")
        if ctx.user.id in (owner, item.requested_by, item.verified_by) or ctx.employee_id == row.employee_id:
            raise ForbiddenError("Pengaju, verifikator dan pemberi keputusan harus berbeda.")
        if item.verified_by:
            if ctx.user.id not in scope.hr or action not in ("approve", "reject"):
                raise ForbiddenError("Keputusan akhir memerlukan HR.")
            route = "hr_final"
        else:
            scope.require(row.office_id, row.employee_id, (row.policy_snapshot or {}).get("driver_contract"))
            if action not in ("verify", "reject"):
                raise ConflictError("Verifikasi supervisor diperlukan.")
        if minutes > item.requested_minutes or action == "reject" and minutes:
            raise ValidationError("Jumlah menit tidak valid.")
        if action == "verify":
            if minutes != item.requested_minutes:
                raise ValidationError("Verifikasi seluruh pengajuan. HR menentukan menit akhir.")
            item.verified_at, item.verified_by = utcnow(), ctx.user.id
            recipients = scope.hr - {owner, ctx.user.id, item.requested_by}
            message = "Lembur Driver telah diverifikasi dan menunggu keputusan HR."
        else:
            item.approved_minutes = minutes
            item.status = "approved" if action == "approve" else "rejected"
            item.decided_by, item.decided_at = ctx.user.id, utcnow()
            recipients = {item.requested_by}
            message = "Keputusan lembur Anda tersedia di aplikasi."
    if action not in ("reject", "cutoff_review") and (not eligible(row) or not 0 < minutes <= row.overtime_minutes):
        raise ValidationError("Periksa status dan batas menit lembur.")
    if action != "reject":
        if stale(row, item.work_snapshot):
            raise ConflictError("Absensi berubah. Ajukan ulang lembur.")
        if await db.scalar(select(overlap_exists()).select_from(AttendanceRecord).where(AttendanceRecord.id == row.id)):
            raise ConflictError("Selesaikan tumpang tindih absensi sebelum memproses lembur.")
    await require_open(db, row.office_id, row.attendance_date, payroll_only=True)
    status = {"verify": "verified", "cutoff_review": "hr_reviewed"}.get(action, item.status)
    for user in recipients:
        db.add(PolicyNotice(organization_id=row.organization_id, user_id=user,
            event=f"driver-ot:{record_id}:{item.requested_at.timestamp()}:{status}:{len((item.pic_review or {}).get('history', []))}", message=message, email_pending=False, push_pending=True))
    result = dict(status=status, minutes=minutes, route=route)
    audit = {**result, "reason": payload.reason.strip()} if action == "cutoff_review" else result
    await log_audit(db, ctx, action="driver.overtime_" + status, resource_type="attendance_record",
                    resource_id=row.id, before=previous, after=audit, request=request)
    await db.commit()
    return result
