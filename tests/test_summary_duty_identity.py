import asyncio
from datetime import datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord
from tests.conftest import auth_headers, engine
from tests.test_dashboard_summary_round1 import JAKARTA, URL, _assignment, _place, _post
from tests.test_phase6_api import _create_employee, _create_office


def test_summary_counts_consecutive_duties_once_each_on_their_start_date(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    post = _post(client, headers, office)
    day = datetime.now(JAKARTA).date() - timedelta(days=2)
    records = []
    for hour in (14, 22):
        start = datetime.combine(day, time(hour), JAKARTA)
        end = start + timedelta(hours=8)
        duty = _assignment(client, headers, org_id, office, post, employee, start, end, day)
        records.append(
            AttendanceRecord(
                organization_id=org_id,
                office_id=UUID(office["id"]),
                employee_id=UUID(employee["id"]),
                roster_assignment_id=UUID(duty["id"]),
                attendance_date=day,
                actual_check_in=start,
                actual_check_out=end,
                occurred_at=start,
                received_at=start,
                attendance_type="check_in",
                status="active",
                attendance_status="present",
                approval_status="not_required",
                source="online",
                idempotency_key=uuid4().hex,
                latitude=0,
                longitude=0,
                gps_accuracy=10,
                verification_metadata={},
                policy_snapshot={},
            )
        )

    async def save_records():
        async with AsyncSession(engine) as db:
            db.add_all(records)
            await db.commit()

    asyncio.run(save_records())
    response = client.get(
        URL,
        headers=headers,
        params={
            "office_id": office["id"],
            "target_date": day.isoformat(),
        },
    )
    assert response.status_code == 200, response.text
    summary = response.json()
    assert summary["active_employees"] == 1
    assert summary["roster"]["scheduled"] == summary["roster"]["present"] == 2
    assert summary["site_attendance"][0]["present"] == 2
    assert summary["attendance"][-1]["present"] == 2

    following = client.get(
        URL,
        headers=headers,
        params={
            "office_id": office["id"],
            "target_date": (day + timedelta(days=1)).isoformat(),
        },
    )
    assert following.status_code == 200, following.text
    previous, checkout_day = following.json()["attendance"][-2:]
    assert previous["date"] == day.isoformat()
    assert previous["scheduled"] == previous["present"] == 2
    assert checkout_day["scheduled"] == checkout_day["present"] == 0
