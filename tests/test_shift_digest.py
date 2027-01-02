import asyncio
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.phase6.shift_digest import checkpoints, generate_shift_digests
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_dashboard_summary_round1 import _assignment, _place, _post
from tests.test_phase6_api import _create_employee, _create_office

URL = "/api/v1/admin/dashboard/shift-digests"


def test_checkpoint_instants_in_east_indonesia():
    start = datetime(2026, 7, 3, 22, tzinfo=ZoneInfo("Asia/Jayapura"))
    assert [stamp.hour for _, stamp in checkpoints(start, start + timedelta(hours=8))] == [
        13,
        17,
        21,
    ]
    assert not checkpoints(start, start)


@pytest.mark.parametrize("catch_up", [False, True])
def test_night_shift_three_unique_checkpoints_scope_and_retry(client, seed, monkeypatch, catch_up):
    def reject_secret_reads(*args):
        pytest.fail("Worker must not query offline grants or sessions")

    monkeypatch.setattr("app.attendance.services.sync_queue.unresolved_duties", reject_secret_reads)
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    zone = ZoneInfo("Asia/Jakarta")
    day = datetime.now(zone).date()
    start = datetime.combine(day, time(22), zone)
    end = start + timedelta(hours=8)
    _assignment(
        client, headers, org_id, office, _post(client, headers, office), employee, start, end, day
    )

    async def tick(now):
        async with AsyncSession(engine, expire_on_commit=False) as db:
            result = await generate_shift_digests(db, now=now.astimezone(UTC))
            await db.commit()
            return result

    assert asyncio.run(tick(start - timedelta(seconds=1))) == 0
    if catch_up:
        delayed = end + timedelta(hours=2)
        assert asyncio.run(tick(delayed)) == 3
        assert asyncio.run(tick(delayed)) == 0
    else:
        for instant in (start, start + timedelta(hours=4), end):
            assert asyncio.run(tick(instant)) == 1
            assert asyncio.run(tick(instant)) == 0
    response = client.get(URL, headers=headers, params={"office_id": office["id"]})
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    rows = response.json()
    assert [r["phase"] for r in rows] == ["end", "middle", "start"]
    assert len({r["id"] for r in rows}) == 3
    assert {r["duty_date"] for r in rows} == {day.isoformat()}
    assert all(row["metrics"]["shortfall"] == 1 for row in rows)
    assert employee["id"] not in response.text
    assert client.get(URL, headers=headers, params={"service_line": "cleaning"}).json() == []
    other = _create_office(client, headers, org_id)
    assigned = secondary_headers(
        client, seed, email="digest@demo.example.com", roles=["office_admin"], office_id=other["id"]
    )
    assert client.get(URL, headers=assigned, params={"office_id": office["id"]}).status_code == 403
    assert client.get(URL, headers=assigned).json() == []
