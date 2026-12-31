"""Ticket 28: duty identity at the boundary between the list and detail panel."""

import asyncio
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, RosterAssignment, RosterPost
from tests.conftest import auth_headers, engine, secondary_headers

URL = "/api/v1/attendance/records"


def test_primary_rows_and_rejected_attempts_are_per_duty(client, seed, employee):
    start = datetime(2026, 5, 1, 14, tzinfo=ZoneInfo("Asia/Jakarta"))
    org = seed["org"].id
    site = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])

    async def insert():
        expected = {}
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(organization_id=org, office_id=site, name="Pintu", code="P01")
            db.add(post)
            await db.flush()
            for offset in (0, 8):
                check_in = start + timedelta(hours=offset)
                check_out = check_in + timedelta(hours=8)
                duty = RosterAssignment(
                    organization_id=org,
                    office_id=site,
                    post_id=post.id,
                    employee_id=person,
                    duty_date=start.date(),
                    planned_start=check_in,
                    planned_end=check_out,
                    status="completed",
                )
                db.add(duty)
                await db.flush()
                for rejected in (True, False):
                    at = check_in - timedelta(minutes=int(rejected))
                    record = AttendanceRecord(
                        organization_id=org,
                        office_id=site,
                        employee_id=person,
                        roster_assignment_id=duty.id,
                        attendance_date=start.date(),
                        attendance_type="check_in",
                        occurred_at=at,
                        received_at=at,
                        status="rejected" if rejected else "active",
                        attendance_status="rejected" if rejected else "present",
                        actual_check_in=None if rejected else check_in,
                        actual_check_out=None if rejected else check_out,
                        idempotency_key=f"duty-{offset}-{rejected}",
                    )
                    db.add(record)
                    await db.flush()
                    if rejected:
                        attempt = str(record.id)
                    else:
                        duty.attendance_record_id = record.id
                        expected[str(record.id)] = (str(duty.id), attempt)
        return expected

    expected = asyncio.run(insert())
    admin = auth_headers(client)
    other = secondary_headers(
        client,
        seed,
        email="outside@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )

    def listing(day, headers):
        response = client.get(
            URL, headers=headers, params={"primary_only": True, "date_from": day, "date_to": day}
        )
        assert response.status_code == 200, response.text
        return response.json()

    rows = listing("2026-05-01", admin)
    assert rows["total"] == 2
    assert {r["id"] for r in rows["items"]} == set(expected)
    assert listing("2026-05-02", admin)["total"] == 0
    assert listing("2026-05-01", other)["total"] == 0
    matrix = "/api/v1/attendance/matrix"
    params = {"date_from": "2026-05-01", "date_to": "2026-05-31", "page_size": 1}
    result = client.get(matrix, headers=admin, params=params)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["total"] == body["pages"] == 1
    records = body["items"][0]["records"]
    assert [r["roster_assignment_id"] for r in records] == [v[0] for v in expected.values()]
    assert all(r["office_timezone"] == "Asia/Jakarta" for r in records)
    assert all(r["attendance_date"] == "2026-05-01" for r in records)
    assert {r["post_name"] for r in records} == {"Pintu"}
    assert all(r["organization_name"] and r["service_line"] == "security" for r in records)
    for sort in ["employee_name", "actual_check_in", "actual_check_out", "actual_work_minutes"]:
        response = client.get(
            URL, headers=admin, params={"sort_by": sort, "sort_order": "asc", "primary_only": True}
        )
        assert response.status_code == 200, response.text
        if sort in ("actual_check_in", "actual_check_out"):
            assert [r["id"] for r in response.json()["items"]] == list(expected)
    for row in records:
        assert (
            not {"selfie_frame", "photo_url", "similarity_score", "biometric_result"} & row.keys()
        )
    assert client.get(matrix, headers=other, params=params).json()["total"] == 0
    assert (
        client.get(matrix, headers=other, params={**params, "office_id": str(site)}).status_code
        == 403
    )
    assert (
        client.get(matrix, headers=admin, params={**params, "date_to": "2026-06-01"}).status_code
        == 422
    )
    assert (
        client.get(matrix, headers=admin, params={**params, "search": "absent-name"}).json()[
            "total"
        ]
        == 0
    )
    assert client.get(matrix, headers=admin, params={**params, "page": 2}).json()["items"] == []
    for row in rows["items"]:
        duty_id, attempt = expected[row["id"]]
        assert row["attendance_date"] == "2026-05-01"
        assert row["roster_assignment_id"] == duty_id
        path = f"{URL}/{row['id']}"
        assert client.get(path, headers=admin).json()["roster_assignment_id"] == duty_id
        attempts = client.get(path + "/attempts", headers=admin).json()
        assert [(r["id"], r["roster_assignment_id"]) for r in attempts] == [(attempt, duty_id)]
        assert client.get(path + "/timeline", headers=admin).json() == {
            "events": [],
            "corrections": [],
        }
        for endpoint in (path, path + "/attempts", path + "/timeline"):
            assert client.get(endpoint, headers=other).status_code == 404

    async def check_site():
        from uuid import uuid4

        import pytest

        from app.attendance.repositories import get_record, list_records
        from app.core.exceptions import ForbiddenError
        from app.models.entities import User
        from app.permissions.context import AUDITOR, RoleGrantInfo, TenantContext

        ctx = TenantContext(
            user=User(organization_id=org),
            roles={AUDITOR},
            grants=[RoleGrantInfo(AUDITOR, org, uuid4())],
        )
        key = UUID(next(iter(expected)))
        async with AsyncSession(engine) as db:
            assert await list_records(db, ctx, page=1, page_size=1, page_by_employee=True) == (
                [],
                0,
            )
            with pytest.raises(ForbiddenError):
                await get_record(db, ctx, key)
            with pytest.raises(ForbiddenError):
                await list_records(db, ctx, page=1, page_size=1, office_id=site)
            ctx.grants = [RoleGrantInfo(AUDITOR, org, site)]
            assert (await get_record(db, ctx, key)).id == key

    asyncio.run(check_site())
