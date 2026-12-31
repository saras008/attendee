"""HR read models and scheduled access cutoffs. No duty writes in cutoff transactions."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.attendance.schemas import PolicyPreview
from app.attendance.services.policy_versions import effective_layers, merge_rules
from app.core.database import AsyncSessionLocal
from app.core.timezones import local_zone
from app.models.entities import (
    AccessReport,
    AttendanceCorrectionRequest,
    AttendanceRecord,
    BiometricProfile,
    BkoAssignment,
    ClientCompanyUser,
    CriticalApproval,
    SiteDelegation,
    DriverLicense,
    DriverPlacement,
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    EmployeeScheduleAssignment,
    EmployeeShiftAssignment,
    EmploymentExit,
    LeaveRequest,
    Office,
    Organization,
    PersonalBinding,
    Role,
    RosterAssignment,
    ShiftRotationAssignment,
    User,
    UserRole,
    utcnow,
)
from app.services import employee_identity, employment_access
from app.services.audit_service import log_audit
from app.services.independent_review import PRIVILEGED

logger = logging.getLogger(__name__)


async def review(db, org, now):
    day = now.astimezone(local_zone(org.timezone)).date()
    if await db.get(AccessReport, (org.id, day)):
        return
    items = {}

    def flag(uid, reason):
        items.setdefault(str(uid), set()).add(reason)

    for grant in await db.scalars(select(SiteDelegation).where(
        SiteDelegation.organization_id == org.id, SiteDelegation.ends <= now,
        SiteDelegation.revoked.is_(False),
    ).with_for_update()):
        grant.revoked = True
        if grant.reviewer:
            flag(grant.recipient, "Pelimpahan ringkasan lokasi kedaluwarsa")

    rows = await db.execute(
        select(
            User,
            Employee,
            Role.name,
            UserRole.office_id,
            EmployeeOffice.employee_id,
            Office.status,
            Office.deleted_at,
        )
        .select_from(User)
        .outerjoin(Employee, (Employee.user_id == User.id) & (Employee.organization_id == org.id))
        .outerjoin(
            UserRole,
            (UserRole.user_id == User.id)
            & ((UserRole.organization_id == org.id) | UserRole.organization_id.is_(None)),
        )
        .outerjoin(Role, Role.id == UserRole.role_id)
        .outerjoin(
            EmployeeOffice,
            (EmployeeOffice.employee_id == Employee.id)
            & (EmployeeOffice.office_id == UserRole.office_id)
            & (EmployeeOffice.organization_id == org.id),
        )
        .outerjoin(Office, (Office.id == UserRole.office_id) & (Office.organization_id == org.id))
        .where(User.organization_id == org.id, User.deleted_at.is_(None), User.is_active.is_(True))
    )
    names = {}
    for user, person, name, site, assigned, status, deleted in rows:
        if person and (
            person.deleted_at
            or person.status != "active"
            or person.employment_status in employee_identity.ENDED
        ):
            flag(user.id, "Profil tidak aktif")
        if not name:
            flag(user.id, "Tanpa peran")
        if name in PRIVILEGED:
            flag(user.id, "Akses sensitif")
        if site and (not assigned or status != "active" or deleted):
            flag(user.id, "Periksa lokasi lama")
        if (user.last_login_at or user.created_at) < now - timedelta(days=90):
            flag(user.id, "Tidak digunakan 90 hari")
        names.setdefault(user.id, set()).add(name)
    for uid, roles in names.items():
        if "auditor" in roles and roles & PRIVILEGED:
            flag(uid, "Konflik audit dan administrasi")
    for member in await db.scalars(
        select(ClientCompanyUser).where(ClientCompanyUser.organization_id == org.id)
    ):
        if member.driver_delegation and member.driver_delegation.get("end", "") < day.isoformat():
            flag(member.user_id, "Pelimpahan Driver kedaluwarsa")
    for approval in await db.scalars(
        select(CriticalApproval).where(
            CriticalApproval.organization_id == org.id,
            CriticalApproval.state.in_(("pending", "approved")),
        )
    ):
        if approval.expires_at <= now:
            flag(approval.requester, "Persetujuan kedaluwarsa")
        if approval.requester == approval.reviewer:
            flag(approval.requester, "Persetujuan sendiri")
    await db.execute(
        insert(AccessReport)
        .values(
            organization_id=org.id,
            day=day,
            findings=[{"user_id": k, "issues": sorted(v)} for k, v in items.items()],
        )
        .on_conflict_do_nothing()
    )


async def work(db, person, day):
    org = person.organization_id

    async def keys(model, *conditions):
        return list(
            await db.scalars(select(model.id).where(model.organization_id == org, *conditions))
        )

    shifts = [
        f"Shift harian · {work_date}"
        for work_date in await db.scalars(
            select(EmployeeDailyShift.work_date)
            .where(
                EmployeeDailyShift.organization_id == org,
                EmployeeDailyShift.employee_id == person.id,
                EmployeeDailyShift.work_date >= day,
                EmployeeDailyShift.shift_id.is_not(None),
            )
            .order_by(EmployeeDailyShift.work_date)
        )
    ]
    for label, model in [
        ("Shift", EmployeeShiftAssignment),
        ("Pola kerja", EmployeeScheduleAssignment),
        ("Rotasi", ShiftRotationAssignment),
    ]:
        periods = await db.execute(
            select(model.effective_from, model.effective_until)
            .where(
                model.organization_id == org,
                model.employee_id == person.id,
                model.effective_until >= day,
            )
            .order_by(model.effective_from)
        )
        shifts.extend(f"{label} · {start} – {end}" for start, end in periods)
    reports = await keys(Employee, Employee.permanent_manager_id == person.id, Employee.deleted_at.is_(None))
    pending = 0
    if reports:
        pending += len(
            await keys(
                AttendanceRecord,
                AttendanceRecord.employee_id.in_(reports),
                (AttendanceRecord.approval_status == "pending")
                | (AttendanceRecord.attendance_status == "pending_review"),
            )
        )
        pending += len(
            await keys(
                AttendanceCorrectionRequest,
                AttendanceCorrectionRequest.employee_id.in_(reports),
                AttendanceCorrectionRequest.approval_status == "pending",
            )
        )
        pending += len(
            await keys(
                LeaveRequest,
                LeaveRequest.employee_id.in_(reports),
                LeaveRequest.status == "pending",
                LeaveRequest.supervisor_reviewed_by.is_(None),
            )
        )
    return {
        "pending": pending,
        "jadwal": shifts,
        "tugas": await keys(
            RosterAssignment,
            RosterAssignment.employee_id == person.id,
            RosterAssignment.duty_date >= day,
            RosterAssignment.status.in_(("assigned", "checked_in")),
        ),
        "bko": await keys(
            BkoAssignment,
            BkoAssignment.duty_date >= day,
            BkoAssignment.status == "active",
            (BkoAssignment.replacement_employee_id == person.id)
            | (BkoAssignment.replaces_employee_id == person.id),
        ),
        "bawahan": reports,
    }


async def checklist(db, person, day, duties, roles):
    org, uid = person.organization_id, person.user_id

    async def has(model, *conditions):
        return bool(
            await db.scalar(
                select(model.employee_id)
                .where(model.organization_id == org, model.employee_id == person.id, *conditions)
                .limit(1)
            )
        )

    site = await db.scalar(
        select(Office)
        .join(EmployeeOffice, EmployeeOffice.office_id == Office.id)
        .where(
            EmployeeOffice.employee_id == person.id,
            EmployeeOffice.is_primary,
            EmployeeOffice.organization_id == org,
            Office.organization_id == org,
            Office.deleted_at.is_(None),
            Office.status == "active",
        )
    )
    active = await db.scalar(
        select(User.id).where(
            User.organization_id == org, User.id == uid, User.is_active, User.deleted_at.is_(None)
        )
    )
    checks = {
        "Identitas": bool(person.employee_number and person.full_name),
        "Status aktif": person.status == "active" and person.employment_status == "active",
        "Tanggal mulai": bool(person.hire_date and person.hire_date <= day),
        "Divisi": bool(person.department_id),
        "Jabatan": bool(person.position_id),
        "Atasan": bool(
            await db.scalar(
                select(Employee.id).where(
                    Employee.id == person.manager_id,
                    Employee.organization_id == org,
                    Employee.status == "active",
                    Employee.deleted_at.is_(None),
                )
            )
        ),
        "Lokasi utama": bool(site),
        "Akun": bool(active),
        "Peran": bool(active and roles),
        "Perangkat": bool(
            active
            and await has(
                PersonalBinding, PersonalBinding.user_id == uid, PersonalBinding.state == "active"
            )
        ),
        "Jadwal pertama": bool(duties["jadwal"] or duties["tugas"]),
        "Dokumen": None,
        "Kompetensi": None,
        "Kontrak": None,
    }
    if person.service_line == "driver":
        checks["SIM berlaku"] = await has(DriverLicense, DriverLicense.expires_on >= day)
        checks["Penempatan pengemudi"] = await has(
            DriverPlacement,
            DriverPlacement.start_date <= day,
            (DriverPlacement.end_date.is_(None)) | (DriverPlacement.end_date >= day),
        )
    if site:
        layers = await effective_layers(
            db, org, PolicyPreview(office_id=site.id, on_date=day, position_id=person.position_id)
        )
        rules = merge_rules(layers, site)["rules"]
        if "biometric_required" not in rules:
            checks["Kebijakan biometrik"] = None
        elif rules["biometric_required"]:
            checks["Registrasi wajah"] = await has(
                BiometricProfile,
                BiometricProfile.status == "active",
                BiometricProfile.deleted_at.is_(None),
                BiometricProfile.active_template_id.is_not(None),
            )
    return checks


async def execute(db, key, now):
    job = await db.scalar(
        select(EmploymentExit).where(
            EmploymentExit.id == key,
            EmploymentExit.state == "scheduled",
            EmploymentExit.effective_at <= now,
        )
    )
    if not job:
        return
    person = await db.scalar(
        select(Employee)
        .where(Employee.id == job.employee_id, Employee.organization_id == job.organization_id)
        .with_for_update()
    )
    job = await db.scalar(
        employment_access.scheduled(person)
        .where(EmploymentExit.id == key)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not job:
        return
    if person.user_id:
        user = await db.get(User, person.user_id, with_for_update=True)
        user.is_active = False
        await employment_access.invalidate(db, user)
    person.employment_status = "terminated"
    person.status = "inactive"
    latest = await db.scalar(employee_identity.history(person).limit(1))
    employee_identity.record(
        db, person, latest.period if latest else 1, "change", effective_at=job.effective_at
    )
    await employment_access.end_access(db, person, job.actor_id, job=job)
    await log_audit(
        db,
        None,
        actor_id=job.actor_id,
        action="employee.exit_applied",
        organization_id=job.organization_id,
        resource_type="employee",
        resource_id=person.id,
        after={"effective_at": job.effective_at.isoformat()},
    )


async def run_periodically():
    last = None
    while True:
        try:
            now = utcnow()
            async with AsyncSessionLocal() as db:
                keys = list(
                    await db.scalars(
                        select(EmploymentExit.id).where(
                            EmploymentExit.state == "scheduled", EmploymentExit.effective_at <= now
                        )
                    )
                )
            for key in keys:
                try:
                    async with AsyncSessionLocal.begin() as db:
                        await execute(db, key, now)
                except Exception:  # noqa: BLE001 - isolate retries, never log database payloads
                    logger.error("Employment cutoff failed", extra={"exit_id": str(key)})
            if last != now.replace(minute=0, second=0, microsecond=0):
                async with AsyncSessionLocal() as db:
                    orgs = list(
                        await db.scalars(
                            select(Organization).where(Organization.deleted_at.is_(None))
                        )
                    )
                for org in orgs:
                    async with AsyncSessionLocal.begin() as db:
                        await review(db, org, now)
                last = now.replace(minute=0, second=0, microsecond=0)
        except Exception:  # noqa: BLE001 - isolate retries, never log database payloads
            logger.error("Employment queue unavailable")
        await asyncio.sleep(30)
