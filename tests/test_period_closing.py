import asyncio
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.entities import (
    AttendanceRecord,
    ClientCompany,
    ClientServiceContract,
    EmployeeOffice,
    Organization,
)
from app.phase6.periods import require_billing_open, require_open
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_reports_api import _create_employee, _create_office, _seed_attendance

URL = "/api/v1/reports/periods"


def test_separate_periods(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="period@example.com", roles=["hr_admin"])
    org = seed["org"].id
    site = _create_office(client, admin, org)["id"]
    other = _create_office(client, admin, seed["other"].id)["id"]
    employee = _create_employee(client, admin, org, [site])["id"]
    local = secondary_headers(
        client, seed, email="periodsite@example.com", roles=["office_admin"], office_id=site
    )
    day = date(2025, 1, 26)
    _seed_attendance(org, employee, site, day)
    _seed_attendance(org, employee, site, date(2025, 2, 1))

    async def setup():
        async with AsyncSession(engine) as db:
            company = ClientCompany(organization_id=org, name="Pilot", code="PILOT")
            db.add(company)
            await db.flush()
            contract = ClientServiceContract(
                organization_id=org,
                client_company_id=company.id,
                office_id=UUID(site),
                service_line="driver",
                start_date=date(2025, 1, 1),
            )
            db.add(contract)
            await db.flush()
            contract_id = str(contract.id)
            org_row = await db.get(Organization, org)
            org_row.driver_enabled = True
            for r in await db.scalars(
                select(AttendanceRecord).where(AttendanceRecord.employee_id == UUID(employee))
            ):
                r.actual_check_in = datetime.combine(r.attendance_date, datetime.min.time(), UTC)
                r.actual_check_out = r.actual_check_in + timedelta(minutes=465)
                r.scheduled_check_in = r.actual_check_in
                r.scheduled_check_out = r.actual_check_out
                r.service_line_at_entry = "driver"
                r.policy_snapshot = {"driver_contract": contract_id}
            await db.execute(
                delete(EmployeeOffice).where(EmployeeOffice.employee_id == UUID(employee))
            )
            await db.commit()
            return contract_id

    cid = asyncio.run(setup())
    saved = {"office_id": site, "date_from": str(day), "date_to": str(day), "group_by": "office"}
    recap = client.get("/api/v1/reports/attendance", headers=hr, params=saved)
    assert recap.status_code == 200, recap.text
    assert recap.json()["rows"][0]["key"] == site
    assert recap.json()["summary"]["total_present"] == 1
    assert (
        client.get(
            "/api/v1/reports/attendance", headers=hr, params=saved | {"office_id": other}
        ).status_code
        == 403
    )

    async def change(minutes):
        async with AsyncSession(engine) as db:
            await db.execute(
                update(AttendanceRecord)
                .where(
                    AttendanceRecord.employee_id == UUID(employee),
                    AttendanceRecord.attendance_date == day,
                )
                .values(late_minutes=minutes)
            )
            await db.commit()

    assert client.get(URL, headers=hr, params={"office_id": other}).status_code == 403
    assert client.get(URL, headers=local, params={"office_id": site}).status_code == 403

    def step(p, action, user, code=200):
        res = client.post(
            f"{URL}/{p['id']}",
            headers=user,
            json={
                "version": p["version"],
                "action": action,
                "reason": "Hitung ulang",
                "impact": "Menit",
            },
        )
        assert res.status_code == code, res.text
        return res.json()

    def close(kind, start, end):
        body = {
            "kind": kind,
            "start": start,
            "end": end,
            "office_id": site,
            "deadline": "2025-02-25",
            "contract_id": cid if kind == "billing" else None,
        }
        res = client.post(URL, headers=admin, json=body)
        assert res.status_code == 201, res.text
        assert client.post(URL, headers=admin, json=body).status_code == 409
        data = res.json()
        checked = step(data, "reconcile", admin)
        step(data, "submit", admin, 409)
        pending = step(checked, "submit", admin)
        step(pending, "approve", admin, 403)
        step(pending, "approve", local, 403)
        approved = step(pending, "approve", hr)
        asyncio.run(change(10))
        step(approved, "lock", admin, 409)
        asyncio.run(change(15))
        return step(approved, "lock", admin)

    bill = close("billing", "2025-01-01", "2025-01-31")
    pay = close("payroll", "2025-01-21", "2025-02-20")
    assert bill["summary"]["minutes"] == 465
    assert pay["summary"]["minutes"] == 930 and pay["summary"]["people"] == 1

    async def verify(locked):
        async with AsyncSession(engine) as db:
            if locked:
                with pytest.raises(ConflictError):
                    await require_open(db, site, day)
            else:
                await require_open(db, site, day)
            await require_open(db, site, date(2025, 2, 21))
            run = SimpleNamespace(
                organization_id=org,
                office_id=site,
                period_start=day,
                period_end=day,
                service_line="driver",
            )
            with pytest.raises(ConflictError):
                await require_billing_open(db, run)
            run.service_line = "security"
            await require_billing_open(db, run)

    requested = step(pay, "revise", admin)
    asyncio.run(verify(True))
    step(requested, "reopen", admin, 403)
    new = step(requested, "reopen", hr)
    assert new["revision"] == 2 and new["state"] == "open"
    asyncio.run(verify(False))
    rows = client.get(URL, headers=admin, params={"office_id": site}).json()["items"]
    old = {r["id"]: r for r in rows}
    assert old[bill["id"]] == bill
    assert old[pay["id"]]["summary"] == pay["summary"] and old[pay["id"]]["state"] == "archived"
