import asyncio
import os
from datetime import date

os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-for-tests")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://attendance:local-dev-password@localhost:5432/attendance_test",
)
os.environ.setdefault("REDIS_URL", "redis://:local-dev-password@localhost:6379/0")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "Test-Only-Password-123!")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("WEB_MFA_ENABLED", "false")
os.environ.setdefault(
    "BIOMETRIC_ENCRYPTION_KEYS_JSON",
    '{"v1":"AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="}',
)
os.environ.setdefault("BIOMETRIC_ACTIVE_KEY_VERSION", "v1")
os.environ.setdefault("BIOMETRIC_THRESHOLD_CALIBRATED", "true")
os.environ.setdefault("BIOMETRIC_EXPOSE_SIMILARITY_SCORE", "true")
os.environ.setdefault("BIOMETRIC_APPROVAL_REQUIRED", "true")
# Deterministic tests advance the injected attendance clock to simulate delayed
#/offline submissions. Long session windows keep that clock movement from
# turning into an expiry test; expiry behaviour is covered by unit fixtures.
os.environ.setdefault("BIOMETRIC_SESSION_TTL_SECONDS", "86400")
os.environ.setdefault("BIOMETRIC_CHALLENGE_TTL_SECONDS", "86400")
os.environ.setdefault("ATTENDANCE_SESSION_TTL_SECONDS", "86400")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.biometrics.schemas.enrollment import EnrollmentCaptureRequest
from app.biometrics.services import biometric_administration, biometric_enrollment
from app.biometrics.services.face_liveness import ChallengeResponseLivenessService
from app.biometrics.services.pipeline import FaceProcessingPipeline, get_face_pipeline
from app.permissions.context import TenantContext
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.models import AttendancePolicy, Base, Organization, Role, User, UserRole
from tests.disposable import attest, check_target
from tests.biometric_fixtures import (
    DeterministicFaceEmbeddingService, SyntheticFaceDetectionService,
    SyntheticFaceQualityService, frames_for,
)

settings = get_settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True, poolclass=NullPool)

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Test-Only-Password-123!"


async def _reset_database():
    marker = os.environ.get("FIXTURE_DB_MARKER", "")
    check_target(settings.app_env, engine.url, marker)
    async with engine.begin() as connection:
        await attest(connection, marker)
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
        await connection.run_sync(Base.metadata.drop_all)
        # A preceding Alembic upgrade leaves standalone reader functions behind.
        # Restore the pre-migration fixture after dropping their table policies.
        await connection.exec_driver_sql("DROP FUNCTION IF EXISTS public.office_reader_allowed(uuid, uuid)")
        await connection.exec_driver_sql("DROP FUNCTION IF EXISTS public.security_reader_allowed(uuid, uuid)")
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text(
            "ALTER TABLE offices ADD COLUMN IF NOT EXISTS location "
            "geography(Point,4326) GENERATED ALWAYS AS "
            "(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography) STORED"
        ))
        await connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_offices_location_gist ON offices USING gist (location)"
        ))


async def _reset_and_seed():
    await _reset_database()
    return await seed_test_identities()


async def seed_test_identities():
    """Seed synthetic actors after either ORM setup or isolated forward migrations."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        org = Organization(name="Primary Org", code="PRIMARY", timezone="Asia/Jakarta")
        other = Organization(name="Other Org", code="OTHER", timezone="Asia/Jakarta")
        db.add_all([org, other])
        await db.flush()
        roles = {}
        for name in (
            "super_admin", "hr_admin", "office_admin", "supervisor", "employee", "auditor",
            "client_viewer", "bujp_admin", "squad_leader", "korlap",
        ):
            role = Role(name=name, description=name)
            db.add(role)
            roles[name] = role
        await db.flush()
        admin = User(
            organization_id=org.id, email=ADMIN_EMAIL, full_name="Admin",
            password_hash=hash_password(ADMIN_PASSWORD), is_active=True,
        )
        db.add(admin)
        await db.flush()
        db.add(UserRole(user_id=admin.id, role_id=roles["super_admin"].id))
        await db.commit()
        return {
            "org": org, "other": other, "roles": roles, "admin": admin,
            "admin_password": ADMIN_PASSWORD,
        }


@pytest.fixture
def seed():
    return asyncio.run(_reset_and_seed())


def _build_pipeline() -> FaceProcessingPipeline:
    return FaceProcessingPipeline(
        settings=settings,
        detector=SyntheticFaceDetectionService(),
        quality=SyntheticFaceQualityService(),
        liveness=ChallengeResponseLivenessService(settings),
        embedding=DeterministicFaceEmbeddingService(),
    )


@pytest.fixture
def client(seed):
    async def override_get_db():
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    pipeline = _build_pipeline()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_face_pipeline] = lambda: pipeline
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def auth_headers(client: TestClient, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD):
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def secondary_headers(
    client: TestClient, seed_data, *, email: str, roles: list[str],
    organization_id=None, office_id=None,
):
    """Create an employee + account through public APIs and return its auth headers."""
    admin_headers = auth_headers(client)
    org_id = organization_id or seed_data["org"].id
    employee_response = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=admin_headers,
        json={
            "employee_number": "AUTH-" + email.split("@")[0].upper().replace(".", "-"),
            "full_name": email.split("@")[0],
            "office_ids": [str(office_id)] if office_id and {"squad_leader", "korlap"}.intersection(roles) else [],
            "email": email,
        },
    )
    assert employee_response.status_code == 201, employee_response.text
    employee_id = employee_response.json()["id"]
    grants = []
    for role in roles:
        grant = {"name": role}
        if role != "super_admin":
            grant["organization_id"] = str(org_id)
        if role in {"office_admin", "bujp_admin", "squad_leader", "korlap"} and office_id:
            grant["office_id"] = str(office_id)
        grants.append(grant)
    account_response = client.post(
        f"/api/v1/employees/{employee_id}/account",
        headers=admin_headers,
        json={"email": email, "password": ADMIN_PASSWORD, "roles": grants},
    )
    assert account_response.status_code == 200, account_response.text
    return auth_headers(client, email)


OFFICE_FIXTURE_PAYLOAD = {
    "name": "Attendance Office", "code": "ATT-HQ", "address": "Jl. Sudirman",
    "latitude": -6.2, "longitude": 106.8, "geofence_radius": 120,
}
EMPLOYEE_FIXTURE_EMAIL = "karyawan.absen@primary.example.com"


async def _seed_org_policy(organization_id, *, biometric_required):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        db.add(AttendancePolicy(
            organization_id=organization_id, name="Default", code="DEFAULT",
            biometric_required=biometric_required,
            effective_from=date(2020, 1, 1), effective_until=date(2100, 12, 31),
        ))
        await db.commit()


async def record_face_consent(seed, employee_id):
    from datetime import timedelta
    from app.models.entities import Employee, PrivacyCase, utcnow

    async with AsyncSession(engine) as db:
        person = await db.get(Employee, employee_id)
        db.add(PrivacyCase(organization_id=person.organization_id, employee_id=person.id,
                           subject_user=person.user_id, creator=seed["admin"].id,
                           kind="face_consent", state="active", reference=f"BIO-{person.id.hex}",
                           review_at=utcnow() + timedelta(days=30)))
        await db.commit()


async def _enroll_active_template(seed, employee_id):
    """Run the biometric enrolment services so the employee gets an active template."""
    await record_face_consent(seed, employee_id)
    pipeline = _build_pipeline()
    async with AsyncSession(engine, expire_on_commit=False) as db:
        admin = await db.get(User, seed["admin"].id)
        ctx = TenantContext(user=admin, roles={"super_admin"})
        enrollment, session_token, nonce = await biometric_enrollment.create_session(
            db, ctx, employee_id, pipeline,
        )
        await biometric_enrollment.capture(
            db, ctx, enrollment.id,
            EnrollmentCaptureRequest(
                session_token=session_token, nonce=nonce,
                challenge_response=enrollment.challenge_type,
                frames=frames_for(enrollment.challenge_type),
            ),
            pipeline,
        )
        enrollment, _ = await biometric_enrollment.submit(db, ctx, enrollment.id, session_token)
        await biometric_administration.approve(db, ctx, enrollment.id)
        await db.commit()


def employee_context(client, seed, *, biometric_required=False):
    """Create an office, an active org policy, an employee placed in it, and an account.

    Returns the employee's auth headers along with the office and employee ids
    so attendance flows can be exercised as a real field worker.
    """
    asyncio.run(_seed_org_policy(seed["org"].id, biometric_required=biometric_required))
    admin_headers = auth_headers(client)
    org_id = seed["org"].id
    office = client.post(
        f"/api/v1/offices?organization_id={org_id}",
        headers=admin_headers, json=OFFICE_FIXTURE_PAYLOAD,
    )
    assert office.status_code == 201, office.text
    office_id = office.json()["id"]
    employee = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=admin_headers,
        json={
            "employee_number": "EMP-ABSEN-01", "full_name": "Karyawan Absen",
            "email": EMPLOYEE_FIXTURE_EMAIL,
            "office_ids": [office_id], "primary_office_id": office_id,
        },
    )
    assert employee.status_code == 201, employee.text
    employee_id = employee.json()["id"]
    account = client.post(
        f"/api/v1/employees/{employee_id}/account",
        headers=admin_headers,
        json={
            "email": EMPLOYEE_FIXTURE_EMAIL, "password": ADMIN_PASSWORD,
            "roles": [{"name": "employee", "organization_id": str(org_id)}],
        },
    )
    assert account.status_code == 200, account.text
    return {
        "headers": auth_headers(client, EMPLOYEE_FIXTURE_EMAIL),
        "employee_id": employee_id,
        "office_id": office_id,
    }


@pytest.fixture
def employee(client, seed):
    return employee_context(client, seed)


@pytest.fixture
def enrolled_employee(client, seed):
    """An employee whose policy requires biometrics and who has an active template."""
    context = employee_context(client, seed, biometric_required=True)
    asyncio.run(_enroll_active_template(seed, context["employee_id"]))
    return context
