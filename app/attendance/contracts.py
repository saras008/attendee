from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class WorkWindow:
    """Resolved schedule for one attendance workday. All datetimes are UTC-aware."""

    organization_id: UUID
    employee_id: UUID
    workday: date
    timezone: str
    schedule_id: UUID | None
    shift_id: UUID | None
    kind: str
    is_working_day: bool
    non_work_reason: str | None
    scheduled_start: datetime | None
    scheduled_end: datetime | None
    core_start: datetime | None
    core_end: datetime | None
    window_start: datetime | None
    window_end: datetime | None
    required_minutes: int
    break_minutes: int
    grace_minutes: int


@dataclass(frozen=True)
class GeofenceResult:
    status: str
    distance_meters: float | None
    allowed_radius_meters: int
    gps_accuracy_meters: float
    office_id: UUID
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "distance_meters": self.distance_meters,
            "allowed_radius_meters": self.allowed_radius_meters,
            "gps_accuracy_meters": self.gps_accuracy_meters,
            "office_id": str(self.office_id),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PolicySnapshot:
    policy_id: UUID
    organization_id: UUID
    office_id: UUID | None
    values: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"policy_id": str(self.policy_id), "organization_id": str(self.organization_id),
                "office_id": str(self.office_id) if self.office_id else None, **self.values}


@dataclass(frozen=True)
class BiometricEvidenceResult:
    status: str
    verification_id: UUID | None
    rejection_reason: str | None
    liveness_status: str
    model_version: str | None


@dataclass(frozen=True)
class CalculationResult:
    scheduled_start: datetime | None
    scheduled_end: datetime | None
    actual_check_in: datetime | None
    actual_check_out: datetime | None
    late_minutes: int
    early_departure_minutes: int
    break_minutes: int
    actual_work_minutes: int
    overtime_minutes: int
    attendance_status: str
    exception_codes: tuple[str, ...]
    applied_grace_minutes: int | None = None
