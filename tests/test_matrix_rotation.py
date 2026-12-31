import asyncio
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    CompanyHoliday,
    EmployeeQualification,
    LeaveAbsence,
    QualificationRule,
    RosterAssignment,
    RosterPost,
)
from tests.conftest import auth_headers, engine
from tests.test_shift_matrix_api import _create_shift
from tests.test_shifts_api import _create_office

ROOT = "/api/v1/shift-matrix"
MONDAY = date(2031, 6, 2)


def test_rotation_respects_anchor_holidays_leave_off_and_preview(client, seed, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    person = employee["employee_id"]
    org = seed["org"].id
    week = {"office_id": site, "week_start": MONDAY.isoformat()}
    morning = _create_shift(seed, site, name="Pagi", code="P", start=time(7), end=time(15))
    night = _create_shift(seed, site, name="Malam", code="M", start=time(22), end=time(6))
    early = _create_shift(seed, site, name="Dini", code="D", start=time(5), end=time(13))
    other = _create_office(client, admin, org)
    foreign = _create_shift(seed, other["id"], name="Pagi", code="P", start=time(7), end=time(15))

    async def arrange():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                CompanyHoliday(
                    organization_id=org, holiday_date=MONDAY + timedelta(days=2), name="Libur"
                )
            )
            db.add(
                LeaveAbsence(
                    organization_id=org,
                    employee_id=UUID(person),
                    start_date=MONDAY + timedelta(days=3),
                    end_date=MONDAY + timedelta(days=3),
                )
            )

    asyncio.run(arrange())
    off = client.put(
        ROOT + "/cell",
        headers=admin,
        json={
            "office_id": site,
            "employee_id": person,
            "work_date": "2031-06-03",
            "shift_id": None,
        },
    )
    assert off.status_code == 200, off.text
    payload = {
        **week,
        "employee_ids": [person],
        "cycle": [morning, morning, night, night, None, None],
        "cycle_start": "2031-06-01",
        "preview": True,
        "expected_updated_at": off.json()["updated_at"],
    }

    def post(**body):
        return client.post(ROOT + "/rotation", headers=admin, json={**payload, **body})

    assert (
        client.post(ROOT + "/rotation", headers=employee["headers"], json=payload).status_code
        == 403
    )
    for start in ("0001-01-01", "9999-12-27"):
        assert post(week_start=start).status_code == 422
    assert post(employee_ids=[str(uuid4())]).status_code == 403
    for cycle in ([foreign], [None], [early, night], []):
        assert post(cycle=cycle).status_code == 422
    plan = post()
    assert plan.status_code == 200, plan.text
    assert (plan.json()["filled"], plan.json()["skipped"]) == (4, 3)
    expected = {row["work_date"]: row["shift_id"] for row in plan.json()["cells"]}
    assert expected == {
        "2031-06-02": morning,
        "2031-06-06": None,
        "2031-06-07": morning,
        "2031-06-08": morning,
    }

    def view():
        return client.get(ROOT, headers=admin, params=week).json()["rows"][0]["cells"]

    assert view() == {"2031-06-03": None}
    apply = {"preview": False, "expected_filled": 4, "preview_hash": plan.json()["preview_hash"]}
    assert post(**apply, cycle=[night]).status_code == 409
    assert post(**apply).status_code == 200
    assert post(**apply).status_code == 409
    assert view() == {**expected, "2031-06-03": None}


def test_rest_travel_daily_limit_and_qualification_rechecked_on_publish(client, seed, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    person = employee["employee_id"]
    org = seed["org"].id
    other = _create_office(client, admin, org)
    morning = _create_shift(seed, site, name="Pagi", code="P", start=time(7), end=time(15))
    afternoon = _create_shift(seed, site, name="Siang", code="S", start=time(15), end=time(23))
    night = _create_shift(seed, site, name="Malam", code="M", start=time(22), end=time(6))

    def policy(travel):
        response = client.put(
            ROOT + "/policy/" + site,
            headers=admin,
            json={"minimum_rest_minutes": 480, "max_daily_minutes": 720, "travel_minutes": travel},
        )
        assert response.status_code == 200, response.text

    policy(61)

    async def arrange():
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(
                organization_id=org, office_id=UUID(other["id"]), name="Pos", code="P"
            )
            db.add(post)
            await db.flush()
            db.add(
                RosterAssignment(
                    organization_id=org,
                    office_id=post.office_id,
                    employee_id=UUID(person),
                    post_id=post.id,
                    planned_start=datetime(2031, 6, 2, 9, tzinfo=UTC),
                    planned_end=datetime(2031, 6, 2, 10, tzinfo=UTC),
                    duty_date=MONDAY,
                )
            )
            db.add(
                QualificationRule(
                    organization_id=org,
                    office_id=UUID(site),
                    service_line="security",
                    mandatory=True,
                    code="KTA",
                    reminders=[],
                )
            )
            proof = EmployeeQualification(
                organization_id=org,
                employee_id=UUID(person),
                code="KTA",
                valid_from=MONDAY,
                expires_on=MONDAY + timedelta(days=3),
            )
            db.add(proof)
            await db.flush()
            return proof.id

    key = asyncio.run(arrange())

    def set_day(offset, *ids):
        return client.put(
            ROOT + "/cell",
            headers=admin,
            json={
                "employee_id": person,
                "office_id": site,
                "work_date": (MONDAY + timedelta(days=offset)).isoformat(),
                "shift_ids": ids,
            },
        )

    assert "perjalanan" in set_day(0, morning).text
    policy(60)
    saved = set_day(0, morning)
    assert saved.status_code == 200, saved.text
    assert "harian" in set_day(1, morning, afternoon).text
    assert set_day(2, night).status_code == 200
    assert "istirahat" in set_day(3, morning).text
    assert set_day(3, afternoon).status_code == 200
    assert set_day(4, morning).status_code == 409

    async def revoke():
        async with AsyncSession(engine) as db, db.begin():
            (await db.get(EmployeeQualification, key)).revoked_at = datetime.now(UTC)

    asyncio.run(revoke())
    response = client.post(
        ROOT + "/publish", headers=admin, json={"office_id": site, "week_start": MONDAY.isoformat()}
    )
    assert response.status_code == 409 and "Kompetensi" in response.text
