import asyncio
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AttendanceRecord,
    BillingRun,
    ClientServiceContract,
    RosterAssignment,
    RosterPost,
    UserRole,
)
from app.models.site_performance import WorkOutput
from tests.conftest import auth_headers, engine
from tests.test_client_portal import _client_account, _office


def test_portal_separates_customers_dates_and_site_grant(client, seed, employee):
    admin = auth_headers(client)
    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    today = now.date()
    site = {"id": employee["office_id"]}
    other = _office(client, seed, "OTHER-73")
    org = seed["org"].id
    url = "/api/v1/client-portal/overview"

    def account(line):
        actor, user = _client_account(client, seed, site, f"{line}@portal.example.com")
        response = client.post(
            "/api/v1/client-portal/admin/customers",
            headers=admin,
            json={
                "name": line,
                "code": line.upper(),
                "user_ids": [user],
                "contracts": [
                    {"office_id": o["id"], "service_line": line, "start_date": str(today)}
                    for o in (site, other)
                ],
            },
        )
        assert response.status_code == 201, response.text
        contract = next(c for c in response.json()["contracts"] if c["office_id"] == site["id"])
        return actor, UUID(user), UUID(contract["id"])

    security, user, contract_id = account("security")
    manpower, _, work_contract = account("manpower")
    office = UUID(site["id"])
    worker = UUID(employee["employee_id"])
    common = {"organization_id": org, "office_id": office}

    run_id = uuid4()

    async def stage():
        async with AsyncSession(engine) as db:
            await db.execute(
                update(UserRole).where(UserRole.user_id == user).values(office_id=office)
            )
            db.add(
                BillingRun(
                    **common,
                    id=run_id,
                    generated_by=seed["admin"].id,
                    period_start=today,
                    period_end=today,
                    status="approved",
                    idempotency_key=str(uuid4()),
                    rows=[
                        {
                            "key": "svc",
                            "label": "Internal",
                            "office_id": str(office),
                            "service_line": "security",
                        }
                    ],
                )
            )
            post = RosterPost(**common, name="PRIVATE-73", code="P73", service_line="security")
            db.add(post)
            for day in (today, today - timedelta(days=1)):
                record = AttendanceRecord(
                    **common,
                    employee_id=worker,
                    attendance_type="check_in",
                    status="accepted",
                    attendance_status="present",
                    occurred_at=now,
                    actual_check_in=now,
                    attendance_date=day,
                    service_line_at_entry="security",
                    idempotency_key=str(uuid4()),
                )
                db.add(record)
                await db.flush()
                if day == today:
                    db.add(
                        RosterAssignment(
                            **common,
                            post_id=post.id,
                            employee_id=worker,
                            service_line="security",
                            duty_date=day,
                            planned_start=now - timedelta(minutes=3),
                            planned_end=now + timedelta(hours=2),
                            status="checked_in",
                            attendance_record_id=record.id,
                        )
                    )
            for rejected in (None, 1):
                db.add(
                    WorkOutput(
                        **common,
                        contract_id=work_contract,
                        duty_date=today,
                        target=100,
                        task="PRIVATE-73",
                        conditions="private",
                        members=[str(worker)],
                        unit="piece",
                        reported=100,
                        rejected=rejected,
                    )
                )
            await db.commit()

    asyncio.run(stage())
    for suffix in ("", f"/{run_id}", f"/{run_id}/export"):
        assert client.get("/api/v1/billing/runs" + suffix, headers=security).status_code == 403
    assert client.get("/api/v1/billing/runs", headers=admin).status_code == 200
    assert client.get(url, headers=security, params={"office_id": other["id"]}).status_code == 403
    for actor, line, present, work in ((security, "security", 1, 0), (manpower, "manpower", 0, 1)):
        response = client.get(url, headers=actor)
        assert response.status_code == 200, response.text
        data = response.json()
        assert "PRIVATE-73" not in response.text and str(worker) not in response.text
        assert data["roster"] == data["on_duty"] == data["billing_reports"] == []
        (metric,) = data["service_metrics"]
        assert metric["service_line"] == line
        assert metric["verified_outputs"] == work
        assert metric["filled"] == metric["need"] == metric["on_duty_count"] == present
        assert metric["coverage_pct"] == (100 if present else None)
        assert metric["shortfall"] == 0

    async def move(start, end):
        async with AsyncSession(engine) as db:
            await db.execute(
                update(ClientServiceContract)
                .where(ClientServiceContract.id == contract_id)
                .values(start_date=start, end_date=end)
            )
            await db.commit()

    for first, last in ((1, 2), (-1, -1), (-35, -31)):
        asyncio.run(move(today + timedelta(days=first), today + timedelta(days=last)))
        assert client.get(url, headers=security).status_code == 403
        assert client.get(url, headers=manpower).status_code == 200


def test_portal_midnight_in_two_timezones(client, seed, monkeypatch):
    from app.client_portal import service
    from app.models.entities import Office

    west = _office(client, seed, "JKT-73")
    east = _office(client, seed, "JPR-73")
    viewer, user = _client_account(client, seed, west, "clock@portal.example.com")
    first = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    second = first + timedelta(days=1)

    async def zones():
        async with AsyncSession(engine) as db:
            await db.execute(
                update(Office).where(Office.id == UUID(east["id"])).values(timezone="Asia/Jayapura")
            )
            await db.commit()

    asyncio.run(zones())
    result = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=auth_headers(client),
        json={
            "name": "Calendar",
            "code": "CAL73",
            "user_ids": [user],
            "contracts": [
                {
                    "office_id": office["id"],
                    "service_line": line,
                    "start_date": str(day),
                    "end_date": str(day),
                }
                for office in (west, east)
                for line, day in (("security", first), ("cleaning", second))
            ],
        },
    )
    assert result.status_code == 201, result.text

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return (
                datetime.combine(first, datetime.min.time(), tzinfo=ZoneInfo("UTC"))
                .replace(hour=16)
                .astimezone(tz)
            )

    monkeypatch.setattr(service, "datetime", Frozen)
    result = client.get("/api/v1/client-portal/overview", headers=viewer)
    assert result.status_code == 200, result.text
    sites = {row["office_id"]: row["service_lines"] for row in result.json()["sites"]}
    assert sites == {west["id"]: ["security"], east["id"]: ["cleaning"]}
