import asyncio
from datetime import datetime, timedelta
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.phase6 import report_files
from app.phase6.reports import JAKARTA
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_reports_api import _create_office, _create_employee, _seed_attendance

BASE = "/api/v1/reports/files/personnel"


def test_personnel_export(client, seed):
    headers = auth_headers(client)
    org = seed["org"].id
    office = _create_office(client, headers, org)["id"]
    one, two = [_create_employee(client, headers, org, [office])["id"] for _ in range(2)]
    day = datetime.now(JAKARTA).date() - timedelta(days=2)
    _seed_attendance(org, one, office, day)
    body = dict(date_from=str(day), date_to=str(day), employee_ids=[one, two], kind="xlsx")

    def post(action="export", **changes):
        return client.post(BASE + "/" + action, headers=headers, json={**body, **changes})

    second = _create_office(client, headers, org)["id"]
    third = _create_employee(client, headers, org, [second])["id"]
    assert post("preview", employee_ids=None).json()["count"] >= 3
    assert post("preview", employee_ids=None, office_id=office).json()["count"] == 2
    assert post(employee_ids=[third], office_id=office).status_code == 403
    assert post(employee_ids=[str(uuid4())]).status_code == 403
    assert post(employee_ids=[]).status_code == 422
    assert post(date_from=str(day-timedelta(days=366))).status_code == 422
    assert post("preview").json()["late"] == 1
    assert post("preview", employee_ids=[two]).json()["present"] == 0
    book = load_workbook(BytesIO(post().content))
    assert book["Ringkasan"].max_row == 3
    assert "Tidak ada jadwal" in [r[-1].value for r in book["Rincian"].rows]
    assert post(kind="pdf", employee_ids=[one]).content.startswith(b"%PDF")
    with ZipFile(BytesIO(post(kind="pdf", signatures=True).content)) as z:
        assert len(z.namelist()) == 2
        assert all(z.read(name).startswith(b"%PDF") for name in z.namelist())
    assert "Tidak ada jadwal" in post(kind="csv", employee_ids=[two]).text
    assert post(kind="csv", date_from=str(day-timedelta(days=91))).headers["content-type"].startswith("text/csv")
    job = post(date_from=str(day-timedelta(days=92)), kind="csv").json()
    assert job["state"] == "queued"
    asyncio.run(report_files.run_once(async_sessionmaker(engine, expire_on_commit=False)))
    path = "/api/v1/reports/files/" + job["id"]
    assert client.get(BASE+"/history", headers=headers).json()[0]["state"] == "ready"
    assert "Tidak ada jadwal" in client.get(path, headers=headers).text
    other = secondary_headers(client, seed, email="limited@example.com", roles=["squad_leader"], office_id=office)
    assert client.get(path, headers=other).status_code == 403
    assert client.get(BASE+"/options", headers=other).status_code == 403


def test_personnel_labels_and_spreadsheet_safety():
    from app.phase6.personnel import Selection
    from app.phase6.personnel_render import render, status

    assert status({"code": "B"}) == "Belum waktunya"
    assert status({"code": "L"}) == "Libur"
    assert "Belum check-out" in status({"code": "T", "check_in": "08:00"})
    assert "Perlu tinjauan" in status({"code": "H", "review": True})
    day = datetime.now(JAKARTA).date()
    selection = Selection(date_from=day, date_to=day, kind="xlsx")
    person = dict(id=uuid4(), org=uuid4(), organization="Demo", number="0001", name="=1+1",
                  position=None, rows=[{"date": str(day), "code": "-"}], rate=None,
                  expected=0, present=0, late=0, absent=0)
    book = load_workbook(BytesIO(render(selection, [person])))
    assert book["Rincian"]["C2"].data_type == "s"
    assert book["Ringkasan"]["M2"].value == "—"
    selection.kind = "csv"
    assert b"'=1+1" in render(selection, [person])
