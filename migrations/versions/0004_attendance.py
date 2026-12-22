"""Schedules, attendance policies, geofencing, attendance engine and workflows.

Revision ID: 0004_attendance
Revises: 0003_biometrics
Create Date: 2026-11-26
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ExcludeConstraint

revision = "0004_attendance"
down_revision = "0003_biometrics"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")


def _timestamps(with_updated: bool = True):
    columns = [sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)]
    if with_updated:
        columns.append(
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)
        )
    return columns


def _date_range(name: str) -> ExcludeConstraint:
    return ExcludeConstraint(
        ("employee_id", "="),
        (sa.text("daterange(effective_from, effective_until, '[)')"), "&&"),
        using="gist",
        name=name,
    )


def _json_default() -> sa.Column:
    return sa.Column("metadata", sa.JSON, nullable=False, server_default=sa.text("'{}'::json"))


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.add_column(
        "offices",
        sa.Column(
            "geofence_override_enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )

    attendance_columns = [
        ("schedule_id", UUID, {}),
        ("shift_id", UUID, {}),
        ("attendance_date", sa.Date(), {}),
        ("scheduled_check_in", sa.DateTime(timezone=True), {}),
        ("scheduled_check_out", sa.DateTime(timezone=True), {}),
        ("actual_check_in", sa.DateTime(timezone=True), {}),
        ("actual_check_out", sa.DateTime(timezone=True), {}),
        ("check_in_status", sa.String(30), {}),
        ("check_out_status", sa.String(30), {}),
        ("attendance_status", sa.String(30), {"server_default": "pending_review", "nullable": False}),
        ("late_minutes", sa.Integer(), {"server_default": "0", "nullable": False}),
        ("early_departure_minutes", sa.Integer(), {"server_default": "0", "nullable": False}),
        ("actual_work_minutes", sa.Integer(), {"server_default": "0", "nullable": False}),
        ("overtime_minutes", sa.Integer(), {"server_default": "0", "nullable": False}),
        ("policy_snapshot", sa.JSON, {"server_default": sa.text("'{}'::json"), "nullable": False}),
        ("approval_status", sa.String(30), {"server_default": "not_required", "nullable": False}),
    ]
    for name, type_, options in attendance_columns:
        op.add_column("attendance_records", sa.Column(name, type_, **options))
    op.drop_constraint(
        "uq_attendance_records_employee_id", "attendance_records", type_="unique"
    )
    op.create_unique_constraint(
        "uq_attendance_employee_idem", "attendance_records", ["employee_id", "idempotency_key"]
    )
    op.create_index("ix_attendance_records_attendance_date", "attendance_records", ["attendance_date"])
    op.create_index("ix_attendance_records_employee_date", "attendance_records", ["employee_id", "attendance_date"])
    op.create_index(
        "ix_attendance_records_org_date_status",
        "attendance_records",
        ["organization_id", "attendance_date", "attendance_status"],
    )
    op.create_index(
        "uq_attendance_records_active_workday",
        "attendance_records",
        ["employee_id", "attendance_date"],
        unique=True,
        postgresql_where=sa.text("attendance_status NOT IN ('rejected','cancelled')"),
    )
    op.create_check_constraint(
        "ck_attendance_records_attendance_status",
        "attendance_records",
        "attendance_status IN ('present','late','pending_review','rejected','absent','corrected')",
    )
    op.create_check_constraint(
        "ck_attendance_records_approval_status",
        "attendance_records",
        "approval_status IN ('not_required','pending','approved','rejected','not_applicable')",
    )

    # Schedule definitions -------------------------------------------------
    op.create_table(
        "work_schedules",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("schedule_type", sa.String(20), nullable=False),
        sa.Column("timezone", sa.String(60), server_default="Asia/Jakarta", nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=False),
        sa.Column("required_minutes", sa.Integer(), server_default="480", nullable=False),
        sa.Column("core_start_time", sa.Time()),
        sa.Column("core_end_time", sa.Time()),
        sa.Column("window_start_time", sa.Time()),
        sa.Column("window_end_time", sa.Time()),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("organization_id", "code", name="uq_work_schedules_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_work_schedules_org_id"),
        sa.CheckConstraint(
            "schedule_type IN ('fixed','rotating','flexible')", name="ck_work_schedules_type"
        ),
        sa.CheckConstraint(
            "status IN ('active','inactive','archived')", name="ck_work_schedules_status"
        ),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_work_schedules_dates"),
        sa.CheckConstraint("required_minutes BETWEEN 1 AND 1440", name="ck_work_schedules_required"),
    )
    op.create_index("ix_work_schedules_organization_id", "work_schedules", ["organization_id"])

    op.create_table(
        "work_schedule_days",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column(
            "schedule_id", UUID, sa.ForeignKey("work_schedules.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("is_working_day", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("start_time", sa.Time()),
        sa.Column("end_time", sa.Time()),
        sa.Column("break_duration_minutes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("grace_period_minutes", sa.Integer(), server_default="0", nullable=False),
        sa.UniqueConstraint("schedule_id", "weekday", name="uq_work_schedule_days_schedule_weekday"),
        sa.ForeignKeyConstraint(
            ["organization_id", "schedule_id"],
            ["work_schedules.organization_id", "work_schedules.id"],
            name="fk_work_schedule_days_schedule",
        ),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_work_schedule_days_weekday"),
        sa.CheckConstraint("break_duration_minutes >= 0", name="ck_work_schedule_days_break"),
        sa.CheckConstraint("grace_period_minutes >= 0", name="ck_work_schedule_days_grace"),
    )
    op.create_index("ix_work_schedule_days_organization_id", "work_schedule_days", ["organization_id"])
    op.create_index("ix_work_schedule_days_schedule_id", "work_schedule_days", ["schedule_id"])

    op.create_table(
        "shifts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("crosses_midnight", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("break_duration_minutes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("grace_period_minutes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("organization_id", "code", name="uq_shifts_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_shifts_org_id"),
        sa.CheckConstraint("status IN ('active','inactive','archived')", name="ck_shifts_status"),
        sa.CheckConstraint("break_duration_minutes >= 0", name="ck_shifts_break"),
    )
    op.create_index("ix_shifts_organization_id", "shifts", ["organization_id"])
    op.create_foreign_key(
        "fk_attendance_records_schedule_id", "attendance_records", "work_schedules",
        ["schedule_id"], ["id"],
    )
    op.create_foreign_key(
        "fk_attendance_records_shift_id", "attendance_records", "shifts",
        ["shift_id"], ["id"],
    )

    op.create_table(
        "shift_rotations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("cycle_length_days", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("organization_id", "code", name="uq_shift_rotations_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_shift_rotations_org_id"),
        sa.CheckConstraint("cycle_length_days BETWEEN 1 AND 366", name="ck_shift_rotations_cycle"),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_shift_rotations_dates"),
        sa.CheckConstraint(
            "status IN ('active','inactive','archived')", name="ck_shift_rotations_status"
        ),
    )
    op.create_index("ix_shift_rotations_organization_id", "shift_rotations", ["organization_id"])

    op.create_table(
        "shift_rotation_items",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column(
            "rotation_id", UUID, sa.ForeignKey("shift_rotations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("shift_id", UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("rotation_id", "position", name="uq_shift_rotation_items_position"),
        sa.UniqueConstraint("rotation_id", "shift_id", name="uq_shift_rotation_items_shift"),
        sa.ForeignKeyConstraint(
            ["organization_id", "rotation_id"],
            ["shift_rotations.organization_id", "shift_rotations.id"],
            name="fk_shift_rotation_items_rotation",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "shift_id"],
            ["shifts.organization_id", "shifts.id"],
            name="fk_shift_rotation_items_shift",
        ),
        sa.CheckConstraint("position >= 0", name="ck_shift_rotation_items_position"),
    )
    for column in ("organization_id", "rotation_id", "shift_id"):
        op.create_index(f"ix_shift_rotation_items_{column}", "shift_rotation_items", [column])

    op.create_table(
        "shift_rotation_assignments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("rotation_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("cycle_start_date", sa.Date(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=False),
        *_timestamps(with_updated=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "rotation_id"],
            ["shift_rotations.organization_id", "shift_rotations.id"],
            name="fk_shift_rotation_assignments_rotation",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_shift_rotation_assignments_employee",
        ),
        sa.CheckConstraint(
            "effective_until >= effective_from", name="ck_shift_rotation_assignments_dates"
        ),
        _date_range("ex_shift_rotation_assignments_no_overlap"),
    )
    for column in ("organization_id", "rotation_id", "employee_id"):
        op.create_index(f"ix_shift_rotation_assignments_{column}", "shift_rotation_assignments", [column])

    op.create_table(
        "employee_schedule_assignments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("schedule_id", UUID, nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=False),
        sa.Column("assigned_by", UUID, sa.ForeignKey("users.id")),
        *_timestamps(with_updated=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_schedule_assignments_employee",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "schedule_id"],
            ["work_schedules.organization_id", "work_schedules.id"],
            name="fk_employee_schedule_assignments_schedule",
        ),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_employee_schedule_dates"),
        _date_range("ex_employee_schedule_assignments_no_overlap"),
    )
    for column in ("organization_id", "employee_id", "schedule_id"):
        op.create_index(f"ix_employee_schedule_assignments_{column}", "employee_schedule_assignments", [column])

    op.create_table(
        "employee_shift_assignments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("shift_id", UUID, nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=False),
        sa.Column("assigned_by", UUID, sa.ForeignKey("users.id")),
        *_timestamps(with_updated=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_shift_assignments_employee",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "shift_id"],
            ["shifts.organization_id", "shifts.id"],
            name="fk_employee_shift_assignments_shift",
        ),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_employee_shift_dates"),
        _date_range("ex_employee_shift_assignments_no_overlap"),
    )
    for column in ("organization_id", "employee_id", "shift_id"):
        op.create_index(f"ix_employee_shift_assignments_{column}", "employee_shift_assignments", [column])

    # Policies and sessions -------------------------------------------------
    op.create_table(
        "attendance_policies",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("office_id", UUID, sa.ForeignKey("offices.id")),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("geofence_required", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("biometric_required", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("liveness_required", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("geofence_radius_meters", sa.Integer(), server_default="100", nullable=False),
        sa.Column("allowed_early_checkin_minutes", sa.Integer(), server_default="120", nullable=False),
        sa.Column("allowed_late_checkin_minutes", sa.Integer(), server_default="120", nullable=False),
        sa.Column("grace_period_minutes", sa.Integer(), server_default="10", nullable=False),
        sa.Column("allow_offline_submission", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("require_hr_approval", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("require_supervisor_approval", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("overtime_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("overtime_minimum_minutes", sa.Integer(), server_default="30", nullable=False),
        sa.Column("maximum_daily_work_minutes", sa.Integer(), server_default="720", nullable=False),
        sa.Column("allow_multiple_breaks", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("maximum_break_minutes", sa.Integer(), server_default="60", nullable=False),
        sa.Column("timezone", sa.String(60), server_default="Asia/Jakarta", nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("organization_id", "code", name="uq_attendance_policies_org_code"),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_attendance_policies_office",
        ),
        sa.CheckConstraint("geofence_radius_meters > 0", name="ck_attendance_policies_radius"),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_attendance_policies_dates"),
        sa.CheckConstraint("grace_period_minutes >= 0", name="ck_attendance_policies_grace"),
        sa.CheckConstraint(
            "overtime_minimum_minutes >= 0", name="ck_attendance_policies_overtime_min"
        ),
        sa.CheckConstraint(
            "maximum_daily_work_minutes > 0", name="ck_attendance_policies_max_work"
        ),
        sa.CheckConstraint("maximum_break_minutes >= 0", name="ck_attendance_policies_max_break"),
        sa.CheckConstraint(
            "status IN ('active','inactive','archived')", name="ck_attendance_policies_status"
        ),
    )
    op.create_index("ix_attendance_policies_organization_id", "attendance_policies", ["organization_id"])
    op.create_index(
        "ix_attendance_policies_office",
        "attendance_policies",
        ["organization_id", "office_id", "effective_from"],
    )

    op.create_table(
        "attendance_sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("office_id", UUID, nullable=False),
        sa.Column("policy_id", UUID, nullable=False),
        sa.Column("event_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), server_default="issued", nullable=False),
        sa.Column("session_token_hash", sa.String(64), nullable=False),
        sa.Column("biometric_verification_session_id", UUID, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        *_timestamps(with_updated=False),
        sa.UniqueConstraint(
            "biometric_verification_session_id", name="uq_attendance_sessions_bio_session"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_sessions_employee",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_attendance_sessions_office",
        ),
        sa.CheckConstraint(
            "event_type IN ('check_in','check_out')", name="ck_attendance_sessions_event"
        ),
        sa.CheckConstraint(
            "status IN ('issued','consumed','expired','cancelled')",
            name="ck_attendance_sessions_status",
        ),
    )
    for column in ("organization_id", "employee_id", "office_id"):
        op.create_index(f"ix_attendance_sessions_{column}", "attendance_sessions", [column])
    op.create_index(
        "uq_attendance_sessions_active",
        "attendance_sessions",
        ["employee_id", "event_type"],
        unique=True,
        postgresql_where=sa.text("status = 'issued'"),
    )

    # Events, breaks, corrections, approvals and sync -----------------------
    op.create_table(
        "attendance_events",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("attendance_record_id", UUID, sa.ForeignKey("attendance_records.id")),
        sa.Column("event_type", sa.String(30), nullable=False),
        sa.Column("event_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("device_timestamp", sa.DateTime(timezone=True)),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("gps_accuracy_meters", sa.Float(), nullable=False),
        sa.Column("geofence_status", sa.String(30), nullable=False),
        sa.Column("geofence_result", sa.JSON, server_default=sa.text("'{}'::json"), nullable=False),
        sa.Column("biometric_verification_id", UUID),
        sa.Column(
            "biometric_status", sa.String(30), server_default="not_evaluated", nullable=False
        ),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("client_event_id", sa.String(100)),
        sa.Column("source", sa.String(20), server_default="online", nullable=False),
        sa.Column("sync_status", sa.String(30)),
        sa.Column("rejection_reason", sa.String(100)),
        _json_default(),
        *_timestamps(with_updated=False),
        sa.UniqueConstraint("employee_id", "idempotency_key", name="uq_attendance_events_idem"),
        sa.UniqueConstraint("employee_id", "client_event_id", name="uq_attendance_events_client_event"),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_events_employee",
        ),
        sa.CheckConstraint(
            "event_type IN ('check_in','check_out','break_start','break_end')",
            name="ck_attendance_events_type",
        ),
        sa.CheckConstraint(
            "geofence_status IN ('inside','outside','poor_accuracy','unavailable','manual_review')",
            name="ck_attendance_events_geofence",
        ),
        sa.CheckConstraint(
            "biometric_status IN ('not_evaluated','verified','review_required','rejected','not_required')",
            name="ck_attendance_events_biometric",
        ),
        sa.CheckConstraint("source IN ('online','offline')", name="ck_attendance_events_source"),
        sa.CheckConstraint(
            "sync_status IS NULL OR sync_status IN ('accepted','pending_review','rejected','duplicate')",
            name="ck_attendance_events_sync_status",
        ),
    )
    for column in ("organization_id", "employee_id"):
        op.create_index(f"ix_attendance_events_{column}", "attendance_events", [column])
    op.create_index(
        "ix_attendance_events_record", "attendance_events", ["attendance_record_id", "event_timestamp"]
    )
    op.create_index(
        "ix_attendance_events_org_created", "attendance_events", ["organization_id", "created_at"]
    )

    op.create_table(
        "attendance_breaks",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column(
            "attendance_record_id",
            UUID,
            sa.ForeignKey("attendance_records.id"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("duration_minutes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(20), server_default="open", nullable=False),
        *_timestamps(with_updated=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_breaks_employee",
        ),
        sa.CheckConstraint("status IN ('open','closed','cancelled')", name="ck_attendance_breaks_status"),
        sa.CheckConstraint("duration_minutes >= 0", name="ck_attendance_breaks_duration"),
    )
    for column in ("organization_id", "employee_id", "attendance_record_id"):
        op.create_index(f"ix_attendance_breaks_{column}", "attendance_breaks", [column])

    op.create_table(
        "attendance_correction_requests",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column(
            "attendance_record_id",
            UUID,
            sa.ForeignKey("attendance_records.id"),
            nullable=False,
        ),
        sa.Column("requested_change", sa.JSON, nullable=False),
        sa.Column("before_snapshot", sa.JSON, server_default=sa.text("'{}'::json"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approval_status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("reviewed_by", UUID, sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("rejection_reason", sa.Text()),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_corrections_employee",
        ),
        sa.CheckConstraint(
            "approval_status IN ('pending','approved','rejected','withdrawn')",
            name="ck_attendance_corrections_status",
        ),
    )
    for column in ("organization_id", "employee_id", "attendance_record_id"):
        op.create_index(f"ix_attendance_correction_requests_{column}", "attendance_correction_requests", [column])

    op.create_table(
        "attendance_approvals",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column(
            "attendance_record_id",
            UUID,
            sa.ForeignKey("attendance_records.id"),
            nullable=False,
        ),
        sa.Column("approver_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approval_level", sa.String(20), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("comments", sa.Text()),
        *_timestamps(with_updated=False),
        sa.CheckConstraint(
            "approval_level IN ('supervisor','office_admin','hr_admin')",
            name="ck_attendance_approvals_level",
        ),
        sa.CheckConstraint("decision IN ('approved','rejected')", name="ck_attendance_approvals_decision"),
    )
    for column in ("organization_id", "attendance_record_id"):
        op.create_index(f"ix_attendance_approvals_{column}", "attendance_approvals", [column])

    op.create_table(
        "attendance_sync_batches",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("batch_id", sa.String(100), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processing_status", sa.String(20), server_default="processing", nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        *_timestamps(with_updated=False),
        sa.UniqueConstraint(
            "employee_id", "batch_id", name="uq_attendance_sync_batches_employee_batch"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_sync_batches_employee",
        ),
        sa.CheckConstraint(
            "processing_status IN ('processing','completed','partial','failed')",
            name="ck_attendance_sync_batches_status",
        ),
    )
    for column in ("organization_id", "employee_id"):
        op.create_index(f"ix_attendance_sync_batches_{column}", "attendance_sync_batches", [column])

    op.create_table(
        "attendance_exceptions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("attendance_record_id", UUID),
        sa.Column("attendance_event_id", UUID),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("severity", sa.String(20), server_default="warning", nullable=False),
        sa.Column("status", sa.String(20), server_default="open", nullable=False),
        sa.Column("details", sa.JSON, server_default=sa.text("'{}'::json"), nullable=False),
        sa.Column("resolved_by", UUID, sa.ForeignKey("users.id")),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        *_timestamps(with_updated=False),
        sa.CheckConstraint(
            "severity IN ('info','warning','critical')", name="ck_attendance_exceptions_severity"
        ),
        sa.CheckConstraint(
            "status IN ('open','resolved','dismissed')", name="ck_attendance_exceptions_status"
        ),
    )
    for column in ("organization_id", "employee_id"):
        op.create_index(f"ix_attendance_exceptions_{column}", "attendance_exceptions", [column])
    op.create_index(
        "ix_attendance_exceptions_org_code",
        "attendance_exceptions",
        ["organization_id", "code", "status"],
    )

    op.create_table(
        "company_holidays",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("source", sa.String(20), server_default="company", nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        *_timestamps(with_updated=False),
        sa.UniqueConstraint(
            "organization_id", "holiday_date", "source", name="uq_company_holidays_date_source"
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_company_holidays_org_id"),
        sa.CheckConstraint("source IN ('public','company')", name="ck_company_holidays_source"),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_company_holidays_status"),
    )
    op.create_index("ix_company_holidays_organization_id", "company_holidays", ["organization_id"])

    op.create_table(
        "leave_absences",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("employee_id", UUID, nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("leave_type", sa.String(40), server_default="approved_leave", nullable=False),
        sa.Column("source", sa.String(40), server_default="external", nullable=False),
        sa.Column("external_reference", sa.String(100)),
        sa.Column("status", sa.String(20), server_default="approved", nullable=False),
        *_timestamps(with_updated=False),
        sa.UniqueConstraint(
            "organization_id", "source", "external_reference", name="uq_leave_absences_external"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_leave_absences_employee",
        ),
        sa.CheckConstraint("end_date >= start_date", name="ck_leave_absences_dates"),
        sa.CheckConstraint("status IN ('approved','cancelled')", name="ck_leave_absences_status"),
    )
    for column in ("organization_id", "employee_id"):
        op.create_index(f"ix_leave_absences_{column}", "leave_absences", [column])

    op.create_table(
        "attendance_audit_logs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("actor_user_id", UUID, sa.ForeignKey("users.id")),
        sa.Column("employee_id", UUID),
        sa.Column("attendance_record_id", UUID),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("decision", sa.String(30), server_default="info", nullable=False),
        sa.Column("before_data", sa.JSON),
        sa.Column("after_data", sa.JSON),
        _json_default(),
        *_timestamps(with_updated=False),
        sa.CheckConstraint(
            "decision IN ('success','failure','review','info')", name="ck_attendance_audit_decision"
        ),
    )
    op.create_index("ix_attendance_audit_logs_organization_id", "attendance_audit_logs", ["organization_id"])
    op.create_index(
        "ix_attendance_audit_org_created", "attendance_audit_logs", ["organization_id", "created_at"]
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE attendance_records "
        "DROP CONSTRAINT IF EXISTS fk_attendance_records_schedule_id"
    )
    op.execute(
        "ALTER TABLE attendance_records "
        "DROP CONSTRAINT IF EXISTS fk_attendance_records_shift_id"
    )
    for table in (
        "attendance_audit_logs", "leave_absences", "company_holidays", "attendance_exceptions",
        "attendance_sync_batches", "attendance_approvals", "attendance_correction_requests",
        "attendance_breaks", "attendance_events", "attendance_sessions", "attendance_policies",
        "employee_shift_assignments", "employee_schedule_assignments", "shift_rotation_assignments",
        "shift_rotation_items", "shift_rotations", "shifts", "work_schedule_days", "work_schedules",
    ):
        op.drop_table(table)

    op.drop_constraint(
        "ck_attendance_records_approval_status", "attendance_records", type_="check"
    )
    op.drop_constraint(
        "ck_attendance_records_attendance_status", "attendance_records", type_="check"
    )
    op.drop_index("uq_attendance_records_active_workday", table_name="attendance_records")
    op.drop_index("ix_attendance_records_org_date_status", table_name="attendance_records")
    op.drop_index("ix_attendance_records_employee_date", table_name="attendance_records")
    op.execute("DROP INDEX IF EXISTS ix_attendance_records_attendance_date")
    op.execute(
        "ALTER TABLE attendance_records DROP CONSTRAINT IF EXISTS uq_attendance_employee_idem"
    )
    op.execute(
        "ALTER TABLE attendance_records DROP CONSTRAINT IF EXISTS uq_attendance_records_employee_id"
    )
    op.create_unique_constraint(
        "uq_attendance_records_employee_id", "attendance_records", ["employee_id", "idempotency_key"]
    )
    for name in (
        "approval_status", "policy_snapshot", "overtime_minutes", "actual_work_minutes",
        "early_departure_minutes", "late_minutes", "attendance_status", "check_out_status",
        "check_in_status", "actual_check_out", "actual_check_in", "scheduled_check_out",
        "scheduled_check_in", "attendance_date", "shift_id", "schedule_id",
    ):
        op.drop_column("attendance_records", name)
    op.drop_column("offices", "geofence_override_enabled")
