"""Clarifications remain attached to the original overnight duty and official edition."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.attendance import clarification_api as api
from app.core.config import get_settings
from app.models.entities import (
    AttendanceClarification,
    AttendanceRecord,
    ReportEdition,
    RosterAssignment,
    RosterPost,
)
from tests.conftest import auth_headers, engine, secondary_headers

PATH = "/api/v1/attendance/clarifications"
START = datetime(2026, 5, 4, 15, tzinfo=UTC)
END = START + timedelta(hours=8)
DAY = START.date()
SNAPSHOT = {"approved_minutes": 480}


@pytest.fixture
def duties(seed, employee, monkeypatch):
    monkeypatch.setattr(api, "utcnow", lambda: END + timedelta(days=1))
    org = seed["org"].id
    site = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])

    async def insert():
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(organization_id=org, office_id=site, name="Gate", code="P")
            db.add(post)
            await db.flush()
            earlier, night = [
                RosterAssignment(
                    organization_id=org,
                    office_id=site,
                    employee_id=person,
                    post_id=post.id,
                    duty_date=DAY,
                    planned_start=start,
                    planned_end=start + timedelta(hours=8),
                    status="missed",
                )
                for start in (START - timedelta(hours=8), START)
            ]
            db.add_all([earlier, night])
            await db.flush()
            record = AttendanceRecord(
                organization_id=org,
                employee_id=person,
                office_id=site,
                attendance_date=DAY,
                attendance_type="check_in",
                status="rejected",
                attendance_status="rejected",
                approval_status="rejected",
                occurred_at=START,
                roster_assignment_id=night.id,
                idempotency_key=str(uuid4()),
            )
            db.add(record)
            await db.flush()
            night.attendance_record_id = record.id
            return str(earlier.id), str(night.id), str(record.id)

    return asyncio.run(insert())


def test_locked_clarification_requires_official_revision(client, seed, employee, duties):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="decision@primary.example.com", roles=["hr_admin"])
    foreign = secondary_headers(
        client,
        seed,
        email="foreign@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    me = employee["headers"]
    earlier, night, record = duties

    async def lock():
        async with AsyncSession(engine) as db, db.begin():
            edition = ReportEdition(
                office_id=UUID(employee["office_id"]),
                start=DAY,
                end=DAY,
                revision=1,
                payroll=True,
                state="locked",
                history=[{"action": "lock"}],
                snapshot=SNAPSHOT,
            )
            db.add(edition)
            await db.flush()
            return edition.id

    edition_id = asyncio.run(lock())
    options = client.get(PATH + "/duties", headers=me)
    assert options.status_code == 200, options.text
    first, second = options.json()
    assert first["assignment_id"] == night and second["assignment_id"] == earlier
    assert first["record_id"] == record and first["duty_date"] == DAY.isoformat()
    assert datetime.fromisoformat(first["ends_at"]).date() == DAY + timedelta(days=1)
    data = {
        "record_id": record,
        "assignment_id": night,
        "request_id": str(uuid4()),
        "category": "rejection",
        "reason": "Catatan ditolak",
        "evidence": "Buku piket 42",
    }
    assert client.post(PATH, headers=me, json={**data, "assignment_id": earlier}).status_code == 404
    assert client.post(PATH, headers=foreign, json=data).status_code == 404
    assert client.post(PATH, headers=me, json={**data, "evidence": "   "}).status_code == 422
    ready = Barrier(2)

    def send(_):
        ready.wait(timeout=5)
        return client.post(PATH, headers=me, json=data)

    with ThreadPoolExecutor(max_workers=2) as pool:
        left, right = pool.map(send, range(2))
    assert left.status_code == right.status_code == 201, left.text
    assert left.json() == right.json()
    row = left.json()
    assert row["status"] == "revision_requested" and row["number"].startswith("KLR-")
    assert client.post(PATH, headers=me, json={**data, "reason": "Alasan lain"}).status_code == 409
    assert client.get(PATH + "/pending", headers=foreign).json() == []
    assert client.get(PATH + "/pending", headers=me).status_code == 403
    assert not client.get(PATH + "/pending", headers=hr).json()[0]["can_approve"]
    path = f"{PATH}/{row['id']}/decision"
    decision = {"decision": "approve", "comments": "Bukti sesuai", "version": row["version"]}
    assert client.post(path, headers=foreign, json=decision).status_code == 404
    assert client.post(path, headers=hr, json=decision).status_code == 409

    async def verify(state):
        async with AsyncSession(engine) as db:
            original = await db.get(
                ReportEdition, edition_id, options=[undefer(ReportEdition.snapshot)]
            )
            assert original.state == state and original.snapshot == SNAPSHOT
            case = (await db.scalars(select(AttendanceClarification))).one()
            assert case.edition_ids == [str(edition_id)] and str(case.assignment_id) == night
            assert (await db.get(AttendanceRecord, UUID(record))).approval_status == "rejected"

    asyncio.run(verify("locked"))
    result = client.post(
        f"/api/v1/reports/editions/{edition_id}",
        headers=admin,
        json={"action": "reopen", "version": 1, "note": row["number"]},
    )
    assert result.status_code == 200, result.text
    assert result.json()["revision"] == 2 and result.json()["state"] == "draft"
    checks = f"/api/v1/reports/editions/{result.json()['id']}/checks"
    blocked = client.get(checks, headers=hr)
    assert blocked.status_code == 200, blocked.text
    assert "Klarifikasi belum diputuskan" in blocked.json()["blockers"]
    assert data["evidence"] not in blocked.text
    assert client.get(PATH + "/pending", headers=hr).json()[0]["can_approve"]
    ready = Barrier(2)

    def approve(actor):
        ready.wait(timeout=5)
        return client.post(path, headers=actor, json=decision).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(approve, [hr, admin])) == [200, 409]
    assert client.get(PATH + "/pending", headers=hr).json() == []
    assert "Klarifikasi belum diputuskan" not in client.get(checks, headers=hr).json()["blockers"]
    (saved,) = client.get(PATH, headers=me).json()
    assert saved["version"] == 2 and saved["status"] == "approved"
    assert [event["action"] for event in saved["history"]] == ["revision_requested", "approved"]
    assert (
        client.post(PATH, headers=me, json={**data, "request_id": str(uuid4())}).status_code == 409
    )
    asyncio.run(verify("archived"))


def test_unrecorded_duty_deadline_and_new_evidence(client, employee, duties, monkeypatch):
    monkeypatch.setattr(get_settings(), "attendance_clarification_days", 2)
    admin = auth_headers(client)
    me = employee["headers"]
    earlier, night, _ = duties
    data = {
        "assignment_id": earlier,
        "request_id": str(uuid4()),
        "category": "absence",
        "reason": "Penugasan tambahan",
        "evidence": "Catatan piket 1",
    }
    now = START + timedelta(days=2)
    monkeypatch.setattr(api, "utcnow", lambda: now)
    created = client.post(PATH, headers=me, json=data)
    assert created.status_code == 201, created.text
    case = created.json()
    assert case["record_id"] is None and datetime.fromisoformat(case["deadline"]) == now
    path = f"{PATH}/{case['id']}/decision"
    result = client.post(
        path,
        headers=admin,
        json={"decision": "reject", "version": 1, "comments": "Bukti tidak lengkap"},
    )
    assert result.json()["status"] == "rejected"
    data["request_id"] = str(uuid4())
    assert client.post(PATH, headers=me, json=data).status_code == 409
    data["evidence"] = "Catatan piket 2"
    assert client.post(PATH, headers=me, json=data).status_code == 201
    now = END + timedelta(days=2, microseconds=1)
    assert (
        client.post(
            PATH, headers=me, json={**data, "request_id": str(uuid4()), "assignment_id": night}
        ).status_code
        == 409
    )
    assert client.get(PATH + "/duties", headers=me).json() == []


def test_0107_upgrade_downgrade_upgrade_and_tenant_policy(seed):
    """Exercise the migration and a non-owner login inside a disposable schema."""
    from importlib import import_module

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    migration = import_module("migrations.versions.0107_clarification")

    def check(conn):
        run = conn.exec_driver_sql
        run("CREATE SCHEMA clarification_drill")
        run("SET LOCAL search_path TO clarification_drill")
        for table in ("organizations", "users", "attendance_records"):
            run(f"CREATE TABLE {table} (id uuid PRIMARY KEY)")
        for table in ("employees", "offices"):
            run(
                f"CREATE TABLE {table} (organization_id uuid, id uuid, PRIMARY KEY(organization_id,id))"
            )
        run(
            "CREATE TABLE roster_assignments (organization_id uuid, office_id uuid, id uuid, PRIMARY KEY(organization_id,office_id,id))"
        )
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            migration.downgrade()
            assert run("SELECT to_regclass('attendance_clarifications')").scalar() is None
            migration.upgrade()
        assert run(
            "SELECT relrowsecurity FROM pg_class WHERE oid='attendance_clarifications'::regclass"
        ).scalar()
        run("CREATE ROLE clarification_probe NOLOGIN NOBYPASSRLS")
        run("GRANT USAGE ON SCHEMA clarification_drill TO clarification_probe")
        run("GRANT SELECT ON attendance_clarifications TO clarification_probe")
        run("INSERT INTO organizations (id) VALUES (gen_random_uuid()), (gen_random_uuid())")
        run("INSERT INTO users (id) VALUES (gen_random_uuid())")
        run(
            "INSERT INTO offices (organization_id,id) SELECT id,gen_random_uuid() FROM organizations"
        )
        run(
            "INSERT INTO employees (organization_id,id) SELECT id,gen_random_uuid() FROM organizations"
        )
        run("INSERT INTO attendance_records (id) VALUES (gen_random_uuid())")
        run("""INSERT INTO attendance_clarifications
            (id,organization_id,office_id,employee_id,submitted_by,request_id,record_id,duty_date,
             category,reason,evidence,status,deadline,created_at,edition_ids,history)
            SELECT gen_random_uuid(),e.organization_id,o.id,e.id,u.id,gen_random_uuid(),r.id,CURRENT_DATE,
                'hours','Synthetic','Witness','pending',now(),now(),'[]','[]'
            FROM employees e JOIN offices o USING (organization_id) CROSS JOIN users u CROSS JOIN attendance_records r""")
        org = run("SELECT organization_id FROM attendance_clarifications LIMIT 1").scalar()
        run("SET LOCAL ROLE clarification_probe")
        assert run("SELECT count(*) FROM attendance_clarifications").scalar() == 0
        run("SELECT set_config('attendance.clarification_org',$1,true)", (str(org),))
        assert run("SELECT organization_id FROM attendance_clarifications").scalars().all() == [org]

    async def exercise():
        async with engine.connect() as connection:
            await connection.run_sync(check)
            await connection.rollback()

    asyncio.run(exercise())


def test_rejected_attempts_without_roster_backlink(client, seed, employee, duties):
    _, night, _ = duties

    async def insert():
        async with AsyncSession(engine) as db, db.begin():
            for assignment in (UUID(night), None):
                db.add(
                    AttendanceRecord(
                        organization_id=seed["org"].id,
                        employee_id=UUID(employee["employee_id"]),
                        office_id=UUID(employee["office_id"]),
                        attendance_date=DAY,
                        occurred_at=START,
                        attendance_type="check_in",
                        status="rejected",
                        attendance_status="rejected",
                        approval_status="rejected",
                        roster_assignment_id=assignment,
                        idempotency_key=str(uuid4()),
                    )
                )

    asyncio.run(insert())
    me = employee["headers"]
    options = client.get(PATH + "/duties", headers=me).json()
    assert len([option for option in options if option["assignment_id"] == night]) == 2
    (alone,) = [option for option in options if option["assignment_id"] is None]
    response = client.post(
        PATH,
        headers=me,
        json={
            "record_id": alone["record_id"],
            "category": "rejection",
            "reason": "Catatan ditolak",
            "evidence": "Bukti piket",
            "request_id": str(uuid4()),
        },
    )
    assert response.status_code == 201, response.text
    assert client.get(PATH, headers=me).json()[0]["office_timezone"] == "Asia/Jakarta"
