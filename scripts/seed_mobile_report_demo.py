import argparse
import asyncio
import hashlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import (
    AttendanceRecord,
    BillingRun,
    ClientCompany,
    ClientCompanyUser,
    ClientServiceContract,
    Employee,
    GuardCheckpoint,
    Office,
    Organization,
    PatrolScan,
    RosterAssignment,
    RosterPost,
    Role,
    User,
    UserRole,
)

DEMO_TAG = "DEMO-MOBILE-SECURITY"
DEMO_CLIENT_CODE = "DEMO-SECURITY-CLIENT"


async def get_one(db: AsyncSession, model, *where):
    return await db.scalar(select(model).where(*where))


async def seed_security_demo(db: AsyncSession, *, apply: bool) -> dict:
    jakarta = ZoneInfo("Asia/Jakarta")
    today = datetime.now(jakarta).date()

    organization = await get_one(
        db,
        Organization,
        Organization.code == "SLM",
        Organization.deleted_at.is_(None),
    )
    if not organization:
        raise RuntimeError(
            "Organization SLM is required. Run scripts/seed_staging_companies.py first."
        )

    office = await db.scalar(
        select(Office)
        .where(
            Office.organization_id == organization.id,
            Office.deleted_at.is_(None),
        )
        .order_by(Office.created_at, Office.code)
    )
    if not office:
        raise RuntimeError("SLM has no active office.")

    employees = (
        await db.scalars(
            select(Employee)
            .where(
                Employee.organization_id == organization.id,
                Employee.deleted_at.is_(None),
                Employee.status == "active",
                Employee.employee_number.like("SLM-%"),
            )
            .order_by(Employee.employee_number)
        )
    ).all()
    if len(employees) < 5:
        raise RuntimeError(
            "At least five SLM employees are required. Run scripts/seed_staging_companies.py first."
        )

    hr_user = await db.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            User.organization_id == organization.id,
            User.is_active.is_(True),
            Role.name == "hr_admin",
        )
        .order_by(User.email)
    )
    if not hr_user:
        hr_user = await db.scalar(
            select(User).where(
                User.organization_id == organization.id,
                User.is_active.is_(True),
            ).order_by(User.email)
        )
    if not hr_user:
        raise RuntimeError("SLM needs at least one active user for demo billing.")

    summary = {
        "attendance_records": 0,
        "roster_assignments": 0,
        "patrol_scans": 0,
        "billing_runs": 0,
        "contract": False,
        "client_user_links": 0,
    }

    company = await get_one(
        db,
        ClientCompany,
        ClientCompany.organization_id == organization.id,
        ClientCompany.code == DEMO_CLIENT_CODE,
    )
    if not company:
        company = ClientCompany(
            organization_id=organization.id,
            name="DEMO - Security Client",
            code=DEMO_CLIENT_CODE,
            status="active",
        )
        db.add(company)
        await db.flush()
        summary["contract"] = True

    contract = await get_one(
        db,
        ClientServiceContract,
        ClientServiceContract.organization_id == organization.id,
        ClientServiceContract.client_company_id == company.id,
        ClientServiceContract.office_id == office.id,
        ClientServiceContract.service_line == "security",
        ClientServiceContract.contract_reference == f"{DEMO_TAG}-CONTRACT",
    )
    if not contract:
        contract = ClientServiceContract(
            organization_id=organization.id,
            client_company_id=company.id,
            office_id=office.id,
            service_line="security",
            contract_reference=f"{DEMO_TAG}-CONTRACT",
            start_date=today - timedelta(days=60),
            status="active",
        )
        db.add(contract)
        await db.flush()
        summary["contract"] = True

    client_users = (
        await db.scalars(
            select(User)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                User.organization_id == organization.id,
                User.is_active.is_(True),
                Role.name == "client_viewer",
            )
        )
    ).all()
    for client_user in client_users:
        mapping = await get_one(
            db,
            ClientCompanyUser,
            ClientCompanyUser.organization_id == organization.id,
            ClientCompanyUser.client_company_id == company.id,
            ClientCompanyUser.user_id == client_user.id,
        )
        if not mapping:
            db.add(
                ClientCompanyUser(
                    organization_id=organization.id,
                    client_company_id=company.id,
                    user_id=client_user.id,
                )
            )
            summary["client_user_links"] += 1

    post = await get_one(
        db,
        RosterPost,
        RosterPost.organization_id == organization.id,
        RosterPost.office_id == office.id,
        RosterPost.code == "DEMO-SEC-POST",
    )
    if not post:
        post = RosterPost(
            organization_id=organization.id,
            office_id=office.id,
            name="DEMO - Pos Utama Keamanan",
            code="DEMO-SEC-POST",
            service_line="security",
            require_handover_for_checkout=False,
            status="active",
            metadata_json={"demo": True},
        )
        db.add(post)
        await db.flush()

    checkpoint = await get_one(
        db,
        GuardCheckpoint,
        GuardCheckpoint.organization_id == organization.id,
        GuardCheckpoint.office_id == office.id,
        GuardCheckpoint.code == "DEMO-SEC-CP-1",
    )
    if not checkpoint:
        checkpoint = GuardCheckpoint(
            organization_id=organization.id,
            office_id=office.id,
            post_id=post.id,
            name="DEMO - Gerbang Utama",
            code="DEMO-SEC-CP-1",
            qr_token_hash=hashlib.sha256(b"DEMO-SEC-CP-1").hexdigest(),
            latitude=office.latitude,
            longitude=office.longitude,
            geofence_radius_meters=50,
            status="active",
            metadata_json={"demo": True},
        )
        db.add(checkpoint)
        await db.flush()

    period_start = today - timedelta(days=29)
    period_end = today
    workday_count = 0

    for offset in range(30):
        workday = period_start + timedelta(days=offset)
        if workday.weekday() >= 6:
            continue
        workday_count += 1

        for index, employee in enumerate(employees[:5]):
            absent = workday == today - timedelta(days=2) and index == 3
            leave = workday == today - timedelta(days=8) and index == 1
            if absent or leave:
                continue

            late = 12 if (index + workday.day) % 11 == 0 else 0
            is_today = workday == today
            overtime = 45 if not is_today and (index + workday.day) % 13 == 0 else 0
            check_in = datetime(
                workday.year,
                workday.month,
                workday.day,
                7 + (8 if late else 0) // 60,
                55 + late,
                tzinfo=jakarta,
            )
            # Keep the check-in after 08:00 grace-free only when the employee is marked late.
            if late:
                check_in = datetime(
                    workday.year, workday.month, workday.day, 8, 7, tzinfo=jakarta
                )
            check_out = None if is_today and index in {0, 4} else datetime(
                workday.year,
                workday.month,
                workday.day,
                17,
                30 + overtime,
                tzinfo=jakarta,
            )

            work_minutes = (
                int((check_out - check_in).total_seconds() // 60) - 60
                if check_out
                else 0
            )
            work_minutes = max(0, work_minutes)
            attendance_status = "late" if late else "present"
            if is_today and check_out is None:
                attendance_status = "late" if late else "present"

            idem = f"{DEMO_TAG}-ATT-{workday.isoformat()}-{employee.employee_number}"
            existing = await get_one(
                db,
                AttendanceRecord,
                AttendanceRecord.organization_id == organization.id,
                AttendanceRecord.employee_id == employee.id,
                AttendanceRecord.idempotency_key == idem,
            )
            if existing:
                continue

            db.add(
                AttendanceRecord(
                    organization_id=organization.id,
                    employee_id=employee.id,
                    office_id=office.id,
                    attendance_type="check_in",
                    status="completed" if check_out else "active",
                    occurred_at=check_in.astimezone(timezone.utc),
                    received_at=check_in.astimezone(timezone.utc),
                    idempotency_key=idem,
                    latitude=office.latitude,
                    longitude=office.longitude,
                    gps_accuracy=8.0,
                    source="offline" if index % 4 == 3 else "online",
                    verification_metadata={
                        "demo": True,
                        "mobile_simulation": True,
                        "biometric_status": "verified",
                        "liveness_status": "passed",
                        "geofence_status": "inside",
                    },
                    attendance_date=workday,
                    scheduled_check_in=datetime(
                        workday.year, workday.month, workday.day, 8, 0, tzinfo=jakarta
                    ),
                    scheduled_check_out=datetime(
                        workday.year, workday.month, workday.day, 17, 0, tzinfo=jakarta
                    ),
                    actual_check_in=check_in,
                    actual_check_out=check_out,
                    check_in_status="accepted",
                    check_out_status="accepted" if check_out else None,
                    attendance_status=attendance_status,
                    late_minutes=late,
                    early_departure_minutes=0,
                    actual_work_minutes=work_minutes,
                    overtime_minutes=max(0, overtime),
                    policy_snapshot={
                        "demo": True,
                        "geofence_required": True,
                        "biometric_required": True,
                        "grace_minutes": 10,
                    },
                    approval_status="not_required",
                )
            )
            summary["attendance_records"] += 1

    for index, employee in enumerate(employees[:5]):
        assignment_status = "checked_in" if index in {0, 1, 2, 4} else "assigned"
        existing = await get_one(
            db,
            RosterAssignment,
            RosterAssignment.organization_id == organization.id,
            RosterAssignment.office_id == office.id,
            RosterAssignment.post_id == post.id,
            RosterAssignment.employee_id == employee.id,
            RosterAssignment.duty_date == today,
        )
        if existing:
            existing.status = assignment_status
            continue

        planned_start = datetime(today.year, today.month, today.day, 8, 0, tzinfo=jakarta)
        planned_end = datetime(today.year, today.month, today.day, 17, 0, tzinfo=jakarta)
        db.add(
            RosterAssignment(
                organization_id=organization.id,
                office_id=office.id,
                post_id=post.id,
                employee_id=employee.id,
                service_line="security",
                duty_date=today,
                planned_start=planned_start,
                planned_end=planned_end,
                status=assignment_status,
                source="mobile_demo",
                notes=f"{DEMO_TAG}: simulated mobile roster",
            )
        )
        summary["roster_assignments"] += 1

    for index, employee in enumerate(employees[:5]):
        idem = f"{DEMO_TAG}-PATROL-{today.isoformat()}-{employee.employee_number}"
        existing = await get_one(
            db,
            PatrolScan,
            PatrolScan.organization_id == organization.id,
            PatrolScan.employee_id == employee.id,
            PatrolScan.idempotency_key == idem,
        )
        if existing:
            continue
        finding = "incident" if index == 4 else "anomaly" if index == 3 else "normal"
        scanned_at = datetime(
            today.year,
            today.month,
            today.day,
            9 + index,
            15,
            tzinfo=jakarta,
        )
        db.add(
            PatrolScan(
                organization_id=organization.id,
                office_id=office.id,
                checkpoint_id=checkpoint.id,
                employee_id=employee.id,
                scan_method="qr",
                finding_status=finding,
                note=f"{DEMO_TAG}: simulated patrol finding",
                latitude=office.latitude,
                longitude=office.longitude,
                gps_accuracy_meters=8.0,
                distance_meters=12.0,
                geofence_status="inside",
                scanned_at=scanned_at,
                server_received_at=scanned_at,
                idempotency_key=idem,
                metadata_json={"demo": True, "mobile_simulation": True},
            )
        )
        summary["patrol_scans"] += 1

    billing_key = f"{DEMO_TAG}-BILLING-{period_start.isoformat()}-{period_end.isoformat()}"
    billing = await get_one(
        db,
        BillingRun,
        BillingRun.organization_id == organization.id,
        BillingRun.idempotency_key == billing_key,
    )
    if not billing:
        present = workday_count * 5 - 4
        row = {
            "office_id": str(office.id),
            "service_line": "security",
            "scheduled": workday_count * 5,
            "present": max(0, present),
            "bko": 1,
            "alpha": 2,
            "sick": 1,
            "izin": 2,
            "regular_hours": round(workday_count * 5 * 8.0, 1),
            "overtime_hours": 7.5,
            "sla_pct": 96.4,
        }
        now = datetime.now(timezone.utc)
        billing = BillingRun(
            organization_id=organization.id,
            office_id=office.id,
            service_line="security",
            period_start=period_start,
            period_end=period_end,
            status="approved",
            idempotency_key=billing_key,
            generated_by=hr_user.id,
            generated_at=now,
            approved_by=hr_user.id,
            approved_at=now,
            summary={"demo": True, "service_line": "security"},
            rows=[row],
            filters={"demo": True},
        )
        db.add(billing)
        summary["billing_runs"] = 1

    if apply:
        await db.commit()
        print("Applied local demo mobile/report data:")
    else:
        await db.rollback()
        print("Dry run; no demo records were committed:")
    print(f"  Organization: {organization.name} ({organization.code})")
    print(f"  Office: {office.name}")
    print(f"  Attendance records added: {summary['attendance_records']}")
    print(f"  Roster assignments added: {summary['roster_assignments']}")
    print(f"  Patrol scans added: {summary['patrol_scans']}")
    print(f"  Billing runs added: {summary['billing_runs']}")
    print(f"  Contract created/confirmed: {summary['contract']}")
    print(f"  Client viewer links added: {summary['client_user_links']}")
    print("  Demo employees:")
    for employee in employees[:5]:
        print(f"   - {employee.full_name} ({employee.employee_number})")


async def run(apply: bool) -> None:
    settings = get_settings()
    if settings.app_env.strip().lower() in {"prod", "production"}:
        raise RuntimeError("Demo mobile/report data must never be seeded in production")

    async with AsyncSessionLocal() as db:
        database_name = await db.scalar(select(func.current_database()))
        if database_name != "attendance":
            raise RuntimeError(
                f"Expected the local 'attendance' database; refusing database {database_name!r}"
            )
        await seed_security_demo(db, apply=apply)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed clearly labeled local demo data equivalent to accepted security mobile submissions."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit demo records. Without this flag, the transaction is rolled back.",
    )
    args = parser.parse_args()
    asyncio.run(run(args.apply))


if __name__ == "__main__":
    main()
