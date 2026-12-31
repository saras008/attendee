import asyncio
import base64
import re
import zlib
from datetime import timedelta
from io import BytesIO
from uuid import UUID, uuid4

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (ClientCompany, ClientCompanyUser, ClientServiceContract, User,
                                 AttendanceRecord, DriverLicense, DriverTrip, ReportOvertimeRequest, DriverCorrection)
from tests.conftest import engine, secondary_headers
from tests.test_driver_trips import fleet, TRIPS, ROUTE

URL = "/api/v1/driver/reports/"


def pdf_text(content):
    # ReportLab encodes each page as an ASCII85 + deflate stream.
    assert content.startswith(b"%PDF")
    streams = re.findall(rb"\nstream\r?\n(.*?)endstream", content, re.S)
    return b" ".join(zlib.decompress(base64.a85decode(stream.strip(), adobe=True))
                     for stream in streams).replace(b"\\(", b"(").replace(b"\\)", b")")


def test_reports(client, seed, fleet):
    worker, boss, vehicles, proof, attendance = fleet
    viewer = secondary_headers(client, seed, email="client7@example.com", roles=["client_viewer"])
    companies = [uuid4(), uuid4()]
    contracts = [uuid4(), uuid4()]

    async def setup():
        async with AsyncSession(engine) as db:
            org = seed["org"].id
            user = await db.scalar(select(User.id).where(User.email == "client7@example.com"))
            day = (await db.get(AttendanceRecord, UUID(attendance))).attendance_date
            for i, key in enumerate(companies):
                db.add(ClientCompany(id=key, organization_id=org, name=f"Klien{i}", code=f"K{i}"))
                await db.flush()
                db.add(ClientServiceContract(id=contracts[i], organization_id=org, client_company_id=key,
                       office_id=UUID(worker["office_id"]), service_line="driver", start_date=day-timedelta(days=2)))
            db.add(ClientCompanyUser(user_id=user, organization_id=org, client_company_id=companies[0]))
            await db.commit()
            return day
    day = asyncio.run(setup())
    params = dict(start=day, end=day)
    keys = []
    for i, vehicle in enumerate(vehicles):
        payload = dict(proof, route=dict(ROUTE, destination=f"=Rahasia{i}"), vehicle_id=vehicle,
                       km=100)
        res = client.post(TRIPS, headers=worker["headers"], json=payload)
        assert res.status_code == 201, res.text
        keys.append(res.json()["id"])
        res = client.post(TRIPS+"/"+keys[-1]+"/finish", headers=worker["headers"],
                          json=dict(proof, action="complete", km=110+i))
        assert res.status_code == 200, res.text

    async def adjust():
        async with AsyncSession(engine) as db:
            person = UUID(worker["employee_id"])
            (await db.get(DriverLicense, person)).category = "Pimpinan"
            # Historical imports can predate exclusive placements. New trips cannot cross clients.
            for index, key in enumerate(keys):
                (await db.get(DriverTrip, UUID(key))).contract_id = contracts[index]
            trip = await db.get(DriverTrip, UUID(keys[0]))
            trip.flags = ["distance"]
            trip.review = {"effective": {"end_km": 112}}
            uid = await db.scalar(select(User.id).where(User.email == "bosstrip@example.com"))
            db.add(DriverCorrection(trip_id=trip.id, submitted_by=uid, proof=b"proof", reason="Perbaikan",
                                    proposed={"end_km":112}, decision={"action":"approve"}))
            db.add(ReportOvertimeRequest(record_id=UUID(attendance), requested_minutes=90, requested_by=uid))
            await db.commit()
    asyncio.run(adjust())
    korlap = secondary_headers(client, seed, email="korlap7@example.com", roles=["korlap"], office_id=worker["office_id"])

    def get(kind, headers=boss, **extra):
        return client.get(URL+kind, headers=headers, params=params | extra)

    assert get("attendance", worker["headers"]).status_code == 403
    assert get("distance", korlap).status_code == 200
    assert get("distance", korlap, fmt="xlsx").status_code == 403
    assert get("exceptions").json()["totals"]["Baris"] == 2
    assert get("overtime").json()["totals"]["Usulan (mnt)"] == 90
    for kind in ["attendance", "logbook", "distance", "vehicles", "overtime", "productivity", "exceptions"]:
        result = get(kind)
        assert result.status_code == 200, result.text
        data = result.json()
        assert len(data["reports"]) == 7
        sheet = load_workbook(BytesIO(get(kind, fmt="xlsx").content)).active
        assert list(sheet.values)[3:] == [tuple(row) for row in data["rows"]]
        assert sheet["A2"].value == "   |   ".join(f"{k}: {v}" for k, v in data["totals"].items())
        pdf = pdf_text(get(kind, fmt="pdf").content)
        for label, total in data["totals"].items():
            assert f"{label}: {total}".encode() in pdf
        if kind == "logbook":
            assert sheet["F4"].data_type == "s"
    assert get("distance").json()["totals"]["Jarak (km)"] == 23
    assert get("distance", client_id=companies[0], category="Operasional", vehicle_id=vehicles[0],
               employee_id=worker["employee_id"], office_id=worker["office_id"]).json()["totals"]["Jarak (km)"] == 12
    perms = client.get("/api/v1/auth/permissions", headers=viewer).json()["permissions"]
    assert perms["driver.reports"] and perms["driver.portal_only"]
    for kind in ("attendance", "logbook"):
        result = get(kind, viewer)
        assert result.json()["rows"][0][2] == 1
        assert set(result.json()["options"]) == {"office_id"}
        assert all(x not in result.text for x in ("Rahasia", "Klien1", "B123", "Masuk", keys[1], worker["employee_id"]))
        for fmt in ("json", "xlsx", "pdf"):
            assert get(kind, viewer, client_id=companies[1], fmt=fmt).status_code == 403
            assert get("vehicles", viewer, fmt=fmt).status_code == 403
        pdf = pdf_text(get(kind, viewer, fmt="pdf").content)
        assert b"Baris: 1" in pdf and b"Rahasia" not in pdf and b"B123" not in pdf
        sheet = load_workbook(BytesIO(get(kind, viewer, fmt="xlsx").content)).active
        assert list(sheet.values)[3:] == [tuple(result.json()["rows"][0])]
    assert client.get(TRIPS+"/"+keys[1]+"/evidence/start", headers=viewer).status_code in (403, 404)

    async def revoke():
        async with AsyncSession(engine) as db:
            (await db.get(ClientServiceContract, contracts[0])).status = "inactive"
            (await db.get(AttendanceRecord, UUID(attendance))).service_line_at_entry = "manpower"
            await db.commit()
    asyncio.run(revoke())
    assert get("logbook", viewer, fmt="pdf").status_code == 403
    assert get("attendance").json()["rows"] == []
