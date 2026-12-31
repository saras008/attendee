import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.sync_queue import LATE
from app.leave import service
from app.models.entities import (
    AttendanceException,
    AttendanceSession,
    InstallationKey,
    OfflineGrant,
    PersonalBinding,
    User,
)
from app.phase6 import dashboard_summary
from tests.conftest import OFFICE_FIXTURE_PAYLOAD, auth_headers, engine, secondary_headers
from tests.test_dashboard_summary_round1 import URL, _assignment, _post, _set_policy
from tests.test_dashboard_summary_round2 import _add_shift
from tests.test_leave_api import _create, _employee_with_account


@pytest.fixture
def team(client, seed, zone):
    admin = auth_headers(client)
    site = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=admin,
        json={**OFFICE_FIXTURE_PAYLOAD, "timezone": zone},
    )
    assert site.status_code == 201, site.text
    office = site.json()
    supervisor = _employee_with_account(client, seed, number="SUP36", roles=["supervisor"])
    worker = _employee_with_account(
        client,
        seed,
        number="EMP36",
        roles=["employee"],
        manager_id=supervisor["id"],
        office_id=office["id"],
    )
    hr = secondary_headers(client, seed, email="hr36@primary.example.com", roles=["hr_admin"])
    return office, worker, supervisor["headers"], hr


def _approve(client, url, supervisor, hr):
    for reviewer, status in ((supervisor, "pending"), (hr, "approved")):
        response = client.post(url + "/approve", headers=reviewer)
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
    assert client.post(url + "/approve", headers=hr).status_code == 409


def _balance(client, headers, year):
    response = client.get("/api/v1/leave/balances", headers=headers, params={"year": year})
    assert response.status_code == 200, response.text
    data = response.json()
    return data["used_days"], data["pending_days"], data["remaining_days"]


@pytest.mark.parametrize("zone,year", [("Asia/Jakarta", 2031), ("Asia/Jayapura", 2032)])
def test_local_new_year_controls_default_balance_and_cancellation(
    client, seed, team, monkeypatch, zone, year
):
    _, worker, supervisor, hr = team
    headers = worker["headers"]
    now = datetime(2031, 12, 31, 14, 59, tzinfo=UTC)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    created = _create(client, headers, "2032-01-01", "2032-01-01")
    assert created.status_code == 201, created.text
    url = "/api/v1/leave/requests/" + created.json()["id"]
    _approve(client, url, supervisor, hr)
    assert client.get(url, headers=headers).json()["can_cancel"]
    foreign = secondary_headers(
        client,
        seed,
        email="hr36@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    assert client.get(url, headers=foreign).status_code == 404
    assert client.post(url + "/cancel", headers=foreign).status_code == 404
    assert client.post(url + "/cancel", headers=hr).status_code == 403

    now += timedelta(minutes=1)
    assert client.get("/api/v1/leave/balances", headers=headers).json()["year"] == year
    assert client.get(url, headers=headers).json()["can_cancel"] is (year == 2031)
    cancel = client.post(url + "/cancel", headers=headers)
    assert cancel.status_code == (200 if year == 2031 else 409)
    assert client.post(url + "/cancel", headers=headers).status_code == 409
    assert _balance(client, headers, 2032) == ((0, 0, 12) if year == 2031 else (1, 0, 11))


@pytest.mark.parametrize("zone", ["Asia/Jayapura"])
def test_cross_year_leave_restores_quota_and_preserves_running_need(
    client, seed, team, monkeypatch, zone
):
    office, worker, supervisor, hr = team
    headers = worker["headers"]
    start = datetime(2031, 12, 31, 22, tzinfo=ZoneInfo(zone))
    now = start - timedelta(days=2)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    monkeypatch.setattr(dashboard_summary, "now_in_default_zone", lambda: now)
    org = seed["org"].id
    end = start + timedelta(hours=8)
    shift = _add_shift(org, office, start, end)
    _assignment(
        client, hr, org, office, _post(client, hr, office), worker, start, end, start.date(), shift
    )
    asyncio.run(
        _set_policy(
            UUID(office["id"]),
            {
                "staffing_targets": [
                    {"service_line": "security", "shift_id": str(shift), "minimum_people": 2}
                ]
            },
        )
    )

    def request_leave():
        created = _create(client, headers, "2031-12-31", "2032-01-02")
        assert created.status_code == 201, created.text
        assert _create(client, headers, "2031-12-31", "2032-01-02").status_code == 409
        assert _balance(client, headers, 2031) == (0, 1, 11)
        assert _balance(client, headers, 2032) == (0, 2, 10)
        return "/api/v1/leave/requests/" + created.json()["id"]

    url = request_leave()
    _approve(client, url, supervisor, hr)
    assert client.post(url + "/cancel", headers=headers).status_code == 200
    assert client.post(url + "/cancel", headers=headers).status_code == 409
    for year in (2031, 2032):
        assert _balance(client, headers, year) == (0, 0, 12)

    def check_coverage(on_leave):
        response = client.get(URL, headers=hr, params={"office_id": office["id"]})
        assert response.status_code == 200, response.text
        summary = response.json()
        assert summary["snapshot_date"] == "2032-01-01"
        running = summary["running_shift"]
        assert running["basis"] == "staffing_target"
        assert running["need"] == running["shortfall"] == 2
        assert running["filled"] == 0
        assert running["on_leave"] == on_leave

    url = request_leave()
    now = start + timedelta(hours=2)
    check_coverage(0)
    _approve(client, url, supervisor, hr)
    check_coverage(1)
    assert _balance(client, headers, 2031) == (1, 0, 11)
    assert _balance(client, headers, 2032) == (2, 0, 10)


def test_no_primary_office_uses_organization_year(client, seed, monkeypatch):
    worker = _employee_with_account(client, seed, number="NO-SITE36", roles=["employee"])
    now = datetime(2031, 12, 31, 16, 59, tzinfo=UTC)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    url = "/api/v1/leave/balances"
    assert client.get(url, headers=worker["headers"]).json()["year"] == 2031
    now += timedelta(minutes=1)
    assert client.get(url, headers=worker["headers"]).json()["year"] == 2032


@pytest.mark.parametrize("zone", ["Asia/Jakarta"])
def test_unresolved_leave_and_sync_defer_absence_per_duty(client, seed, team, monkeypatch, zone):
    office, worker, supervisor, hr = team
    org = seed["org"].id
    start = datetime(2031, 12, 31, 7, tzinfo=ZoneInfo(zone))
    now = start + timedelta(hours=11)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    monkeypatch.setattr(dashboard_summary, "now_in_default_zone", lambda: now)
    post = _post(client, hr, office)
    duties = []
    for offset in (0, 4):
        begin = start + timedelta(hours=offset)
        duty = _assignment(
            client, hr, org, office, post, worker, begin, begin + timedelta(hours=4), start.date()
        )
        duties.append(UUID(duty["id"]))

    def check_counts(pending, absent):
        response = client.get(URL, headers=hr, params={"office_id": office["id"]})
        assert response.status_code == 200, response.text
        roster = response.json()["roster"]
        assert roster["scheduled"] == 2
        assert roster["present"] == roster["on_leave"] == 0
        assert (roster["pending_review"], roster["absent"]) == (pending, absent)

    check_counts(0, 2)
    created = _create(
        client, worker["headers"], "2031-12-31", "2031-12-31", leave_type="permission"
    )
    assert created.status_code == 201, created.text
    url = "/api/v1/leave/requests/" + created.json()["id"]
    check_counts(2, 0)
    assert client.post(url + "/approve", headers=supervisor).status_code == 200
    check_counts(2, 0)
    assert client.post(url + "/reject", headers=hr).status_code == 200
    check_counts(0, 2)

    async def issue_grant():
        async with AsyncSession(engine) as db, db.begin():
            owner = await db.scalar(
                select(User.id).where(
                    User.organization_id == org,
                    User.email == "emp36@primary.example.com",
                )
            )
            key = InstallationKey(
                organization_id=org,
                installation_hash=uuid4().hex,
                fingerprint=uuid4().hex,
                public_key=b"synthetic",
                assurance="software",
                purpose="personal",
            )
            expires = start + timedelta(hours=4)
            session = AttendanceSession(
                organization_id=org,
                employee_id=UUID(worker["id"]),
                office_id=UUID(office["id"]),
                policy_id=uuid4(),
                event_type="check_in",
                session_token_hash="x" * 64,
                biometric_verification_session_id=uuid4(),
                expires_at=expires,
            )
            db.add_all([key, session])
            await db.flush()
            binding = PersonalBinding(
                organization_id=org,
                user_id=owner,
                employee_id=UUID(worker["id"]),
                key_id=key.id,
                state="active",
                purpose="personal",
                actor_id=seed["admin"].id,
                reason="Synthetic offline duty",
            )
            db.add(binding)
            await db.flush()
            grant = OfflineGrant(
                session_id=session.id,
                binding_id=binding.id,
                assignment_id=duties[0],
                workday=start.date(),
                issued_at=start,
                capture_until=expires,
                policy={"offline_window_minutes": 420},
            )
            db.add(grant)
            await db.flush()
            return grant.id

    async def flag_late(grant_id):
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                AttendanceException(
                    organization_id=org,
                    employee_id=UUID(worker["id"]),
                    code=LATE,
                    details={"grant": str(grant_id)},
                )
            )

    grant_id = asyncio.run(issue_grant())
    check_counts(1, 1)
    now += timedelta(seconds=1)
    check_counts(0, 2)
    asyncio.run(flag_late(grant_id))
    check_counts(1, 1)
