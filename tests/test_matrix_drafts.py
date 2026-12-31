import asyncio
from datetime import date, time
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import LeaveAbsence
from tests.conftest import auth_headers, engine
from tests.test_shift_matrix_api import _create_shift
from tests.test_shifts_api import _create_office

URL = "/api/v1/shift-matrix"
MONDAY = "2031-06-02"


def test_draft_multiple_site_templates_off_clear_and_leave(client, seed, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    person = employee["employee_id"]
    other = _create_office(client, admin, seed["org"].id)["id"]

    def shift(code, start, end, office=site):
        return _create_shift(seed, office, name=code, code=code, start=time(start), end=time(end))

    early = shift("EARLY", 5, 13)
    day = shift("DAY", 14, 22)
    night = shift("NIGHT", 22, 6)
    overlap = shift("OVER", 21, 23)
    foreign = shift("NIGHT", 22, 6, other)

    async def leave():
        async with AsyncSession(engine) as db, db.begin():
            for number, kind in enumerate(("annual", "sick", "permission"), start=4):
                db.add(
                    LeaveAbsence(
                        organization_id=seed["org"].id,
                        employee_id=UUID(person),
                        start_date=date(2031, 6, number),
                        end_date=date(2031, 6, number),
                        leave_type=kind,
                    )
                )

    asyncio.run(leave())
    week = {"office_id": site, "week_start": MONDAY}

    def matrix():
        response = client.get(URL, headers=admin, params=week)
        assert response.status_code == 200, response.text
        return response.json()

    def edit(at=MONDAY, **fields):
        return client.put(
            URL + "/cell",
            headers=admin,
            json={"office_id": site, "employee_id": person, "work_date": at, **fields},
        )

    assert edit(shift_ids=[day, foreign]).status_code == 422
    assert edit(shift_ids=[day, day]).status_code == 422
    assert edit(shift_ids=[day, overlap]).status_code == 422
    assert edit(shift_id=day, clear=True).status_code == 422
    assert edit("2031-06-04", shift_id=day).status_code == 422
    saved = edit(shift_ids=[night, day], expected_updated_at=None)
    assert saved.status_code == 200, saved.text
    assert saved.json()["shift_ids"] == [day, night] and saved.json()["shift_id"] == day
    assert edit("2031-06-03", shift_id=early).status_code == 422
    assert edit(clear=True, expected_updated_at=None).status_code == 409
    off = edit("2031-06-03", shift_id=None, expected_updated_at=saved.json()["updated_at"])
    assert off.status_code == 200, off.text
    assert edit(clear=True, expected_updated_at=saved.json()["updated_at"]).status_code == 409
    view = matrix()
    row = view["rows"][0]
    assert row["total_minutes"] == 960
    assert row["shift_ids"] == {MONDAY: [day, night], "2031-06-03": []}
    assert row["cells"] == {MONDAY: day, "2031-06-03": None}
    assert row["leave_types"] == {
        "2031-06-04": "annual",
        "2031-06-05": "sick",
        "2031-06-06": "permission",
    }
    assert edit("2031-06-03", clear=True).status_code == 200
    assert "2031-06-03" not in matrix()["rows"][0]["cells"]
    generate = {**week, "shift_id": day}
    stale = client.post(
        URL + "/generate",
        headers=admin,
        json={**generate, "expected_updated_at": view["updated_at"]},
    )
    assert stale.status_code == 409
    assert edit("2031-06-08", shift_ids=[]).status_code == 200
    generate.update(expected_updated_at=matrix()["updated_at"])
    preview = client.post(URL + "/generate", headers=admin, json={**generate, "preview": True})
    assert preview.json()["filled"] == 2
    result = client.post(URL + "/generate", headers=admin, json={**generate, "expected_filled": 2})
    assert result.status_code == 200, result.text
    filled = matrix()["rows"][0]["shift_ids"]
    assert filled == {MONDAY: [day, night], "2031-06-03": [day], "2031-06-07": [], "2031-06-08": []}
    assert client.post(URL + "/publish", headers=admin, json=week).status_code == 200
    later = {"office_id": site, "week_start": "2031-06-09"}
    copied = client.post(
        URL + "/generate", headers=admin, json={**later, "workdays": [0, 6], "copy_previous": True}
    )
    assert copied.status_code == 200, copied.text
    row = client.get(URL, headers=admin, params=later).json()["rows"][0]
    assert row["shift_ids"] == {"2031-06-09": [day, night], "2031-06-15": []}
