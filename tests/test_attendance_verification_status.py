from datetime import date, datetime, timezone
from uuid import uuid4

from app.attendance.schemas import AttendanceRecordResponse


def _record(**overrides):
    values = dict(
        id=uuid4(),
        organization_id=uuid4(),
        employee_id=uuid4(),
        employee_name=None,
        employee_number=None,
        shift_name=None,
        office_id=uuid4(),
        attendance_type="check_in",
        status="present",
        attendance_date=date(2026, 1, 5),
        scheduled_check_in=None,
        scheduled_check_out=None,
        actual_check_in=datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc),
        actual_check_out=datetime(2026, 1, 5, 16, 0, tzinfo=timezone.utc),
        check_in_status="on_time",
        check_out_status="on_time",
        attendance_status="present",
        late_minutes=0,
        early_departure_minutes=0,
        actual_work_minutes=480,
        target_work_minutes=480,
        applied_break_minutes=0,
        applied_grace_minutes=0,
        overtime_minutes=0,
        approval_status="approved",
        exception_codes=[],
        office_name=None,
        location_review=None,
        latest_review_decision=None,
        latest_review_comments=None,
        latest_review_at=None,
        occurred_at=datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc),
        received_at=None,
    )
    values.update(overrides)
    return AttendanceRecordResponse.model_validate(values)


def test_verification_status_terverifikasi_when_clean_and_approved():
    record = _record()
    assert record.verification_status == "terverifikasi"


def test_verification_status_ditolak_when_record_rejected():
    record = _record(status="rejected", approval_status="rejected")
    assert record.verification_status == "ditolak"


def test_verification_status_ditolak_when_latest_review_rejected():
    record = _record(latest_review_decision="rejected", approval_status="approved")
    assert record.verification_status == "ditolak"


def test_verification_status_perlu_tinjauan_when_approval_pending():
    record = _record(approval_status="pending")
    assert record.verification_status == "perlu_tinjauan"


def test_verification_status_perlu_tinjauan_when_status_pending_review():
    record = _record(status="pending_review", approval_status="approved")
    assert record.verification_status == "perlu_tinjauan"


def test_verification_status_perlu_tinjauan_when_latest_review_is_review():
    record = _record(latest_review_decision="review", approval_status="approved")
    assert record.verification_status == "perlu_tinjauan"


def test_verification_status_bukti_tidak_lengkap_for_missing_check_in():
    record = _record(exception_codes=["missing_check_in"])
    assert record.verification_status == "bukti_tidak_lengkap"


def test_verification_status_bukti_tidak_lengkap_for_missing_check_out():
    record = _record(exception_codes=["missing_check_out"])
    assert record.verification_status == "bukti_tidak_lengkap"


def test_verification_status_precedence_ditolak_over_pending():
    # rejected wins even if other signals would suggest pending/incomplete
    record = _record(
        status="rejected",
        approval_status="pending",
        latest_review_decision="review",
        exception_codes=["missing_check_out"],
    )
    assert record.verification_status == "ditolak"


def test_verification_status_precedence_pending_over_incomplete():
    record = _record(
        approval_status="pending",
        exception_codes=["missing_check_in"],
    )
    assert record.verification_status == "perlu_tinjauan"


def test_verification_status_not_derived_from_sensitive_fields():
    # The field is coarse and must not expose biometric/similarity/model details;
    # it is computed only from status/approval/review/exception codes.
    record = _record()
    dumped = record.model_dump()
    assert dumped["verification_status"] == "terverifikasi"
    assert "similarity" not in dumped
    assert "model_version" not in dumped
    assert "biometric" not in dumped
