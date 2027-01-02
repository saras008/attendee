"""Regression budget for a scoped employee history read on disposable PostGIS."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.api import _record_responses
from app.attendance.repositories import personal_history
from app.models.entities import (
    AttendanceApproval,
    AttendanceException,
    AttendanceRecord,
    Employee,
    User,
)
from app.permissions.dependencies import get_tenant_context
from tests.conftest import engine


def test_history_sql_budget_and_scoped_decisions(client, seed, employee):
    person = UUID(employee["employee_id"])
    office = UUID(employee["office_id"])
    org = seed["org"].id
    now = datetime(2026, 1, 2, 8, tzinfo=UTC)

    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            for day in range(2):
                at = now + timedelta(days=day)
                record = AttendanceRecord(
                    employee_id=person,
                    office_id=office,
                    organization_id=org,
                    attendance_type="check_in",
                    occurred_at=at,
                    actual_check_in=at,
                    actual_check_out=at + timedelta(hours=1),
                    attendance_date=at.date(),
                    status="accepted",
                    idempotency_key=f"capacity-{day}",
                )
                db.add(record)
                await db.flush()
            for i, company in enumerate((org, org, seed["other"].id)):
                db.add(
                    AttendanceApproval(
                        organization_id=company,
                        attendance_record_id=record.id,
                        approver_user_id=seed["admin"].id,
                        approval_level="hr_admin",
                        decision="approved",
                        comments=f"review-{i}",
                        created_at=now + timedelta(minutes=i),
                    )
                )
            for company, code, link, site in (
                (org, "late", record.id, office),
                (org, "mock_location_signal", None, office),
                (seed["other"].id, "foreign", record.id, office),
            ):
                db.add(
                    AttendanceException(
                        organization_id=company,
                        employee_id=person,
                        attendance_record_id=link,
                        code=code,
                        details={"office_id": str(site), "duty": str(record.attendance_date)},
                    )
                )
            await db.commit()
        async with AsyncSession(engine) as db:
            user = await db.scalar(
                select(User)
                .join(Employee, Employee.user_id == User.id)
                .where(Employee.id == person)
            )
            conn = (await db.connection()).sync_connection
            queries = []

            def count(conn, cursor, statement, parameters, context, many):
                queries.append((statement, parameters))

            event.listen(conn, "before_cursor_execute", count)
            try:
                ctx = await get_tenant_context(user, db)
                assert ctx.employee_id == person
                assert ctx.employee_office_ids == {office}
                assert ctx.roles == {"employee"}
                rows, total, details = await personal_history(db, ctx, page=1, page_size=2)
                assert total == 2
                assert not {"latitude", "longitude", "driver_activities", "idempotency_key"} & set(
                    rows[0]._mapping
                )
                response = await _record_responses(db, rows, release_read_session=True, details=details)
                assert conn.closed and not db.in_transaction()
                assert response[0].employee_name == "Karyawan Absen"
                assert response[0].employee_number == "EMP-ABSEN-01"
                assert response[0].latest_review_comments == "review-1"
                assert response[1].latest_review_decision is None
                assert response[0].exception_codes == ["late", "mock_location_signal"]
                assert response[1].exception_codes == []
                assert len(queries) <= 2
            finally:
                event.remove(conn, "before_cursor_execute", count)

        # Replay exactly the parameterized read the driver received on this fixture.
        sql, params = queries[-1]
        assert sql.startswith("SELECT ") and "attendance_records" in sql
        async with engine.connect() as probe:
            result = await probe.exec_driver_sql(
                "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, params
            )
            plan = result.scalar_one()[0]["Plan"]
            assert plan["Actual Rows"] == 2
            assert plan["Temp Written Blocks"] == 0

    asyncio.run(scenario())
    result = client.get(
        "/api/v1/attendance/records/me",
        params={"page": 3, "page_size": 1},
        headers=employee["headers"],
    )
    assert result.status_code == 200, result.text
    assert result.json()["items"] == []
    assert result.json()["total"] == 2

    for key, expected in (("date_from", "2026-01-03"), ("date_to", "2026-01-02")):
        result = client.get(
            "/api/v1/attendance/records/me",
            params={key: expected},
            headers=employee["headers"],
        )
        assert result.status_code == 200, result.text
        assert result.json()["total"] == 1
        item = result.json()["items"][0]
        assert item["attendance_date"] == expected
        assert item["review_version"] and item["employee_number"] == "EMP-ABSEN-01"
        assert not {"verification_metadata", "policy_snapshot", "history_total", "review_codes"} & item.keys()

    second = client.get(
        "/api/v1/attendance/records/me",
        params={"page": 2, "page_size": 1, "date_from": "2026-01-02", "date_to": "2026-01-03"},
        headers=employee["headers"],
    )
    assert second.status_code == 200, second.text
    assert second.json()["total"] == 2
    assert [row["attendance_date"] for row in second.json()["items"]] == ["2026-01-02"]
