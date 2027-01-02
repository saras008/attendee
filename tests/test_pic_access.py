import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import jwt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import ALGORITHM, settings
from app.models.entities import Employee, User
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_client_portal import _office

API = "/api/v1/client-portal"
PIC = API + "/pic"
PASSWORD = "Synthetic!Only765"


def test_pic_access(client, seed, monkeypatch):
    admin = auth_headers(client)
    staff = secondary_headers(client, seed, email="picstaff@example.com", roles=["hr_admin"])
    foreign = secondary_headers(
        client,
        seed,
        email="foreignpic@example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    a, b = [_office(client, seed, "SITE-" + v)["id"] for v in ["A", "B"]]
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    customer = client.post(
        API + "/admin/customers",
        headers=admin,
        json={
            "name": "Synthetic",
            "code": "PIC70",
            "user_ids": [],
            "contracts": [
                {
                    "office_id": site,
                    "service_line": line,
                    "start_date": str(today - timedelta(days=2)),
                }
                for site, line in ((a, "security"), (a, "cleaning"), (b, "security"))
            ],
        },
    )
    assert customer.status_code == 201, customer.text
    agreements = customer.json()["contracts"]
    key = next(
        row["id"]
        for row in agreements
        if row["office_id"] == a and row["service_line"] == "security"
    )
    other = next(row["id"] for row in agreements if row["office_id"] == b)
    body = {
        "contract_id": key,
        "operation": "create",
        "profile": "main",
        "email": "newpic@example.com",
        "full_name": "PIC A",
        "starts": str(today),
        "reason": "Onboarding",
    }

    async def count():
        async with AsyncSession(engine) as db:
            return await db.scalar(select(func.count(Employee.id)))

    initial = asyncio.run(count())

    def submit(actor, **payload):
        result = client.post(PIC, headers=actor, json=body | payload)
        assert result.status_code == 201, result.text
        assert result.json()["status"] == "pending"
        return PIC + "/" + result.json()["id"]

    approve = {"action": "approve", "reason": "Verified", "password": PASSWORD}
    url = submit(admin)
    assert client.post(url, headers=foreign, json=approve).status_code == 403
    result = client.post(url, headers=staff, json=approve)
    assert result.status_code == 200, result.text
    assert PASSWORD not in result.text
    assert client.post(url, headers=staff, json=approve).status_code == 409
    main = auth_headers(client, body["email"], PASSWORD)
    overview = client.get(API + "/overview", headers=main)
    assert overview.status_code == 200, overview.text
    assert [s["code"] for s in overview.json()["services"]] == ["security"]
    assert client.get(API + "/overview", headers=main, params={"office_id": b}).status_code == 403
    assert client.post(PIC, headers=main, json=body | {"contract_id": other}).status_code == 403
    assert client.get("/api/v1/reports/attendance/export", headers=main).status_code == 403
    assert overview.json()["access"]["pic_profile"] == "main"
    member = submit(main, email="memberpic@example.com", profile="site")
    assert client.post(member, headers=admin, json=approve).status_code == 200
    old = auth_headers(client, "memberpic@example.com", PASSWORD)
    assert client.get(PIC, headers=old).status_code == 403
    move = submit(
        main,
        email="memberpic@example.com",
        operation="change",
        profile="viewer",
        target_id=member.split("/")[-1],
    )
    assert client.get(API + "/overview", headers=old, params={"office_id": b}).status_code == 403
    assert (
        client.post(
            move,
            headers=admin,
            json={"action": "approve", "reason": "Pindah", "destination": other},
        ).status_code
        == 200
    )
    assert client.get(API + "/overview", headers=old).status_code == 401
    new = auth_headers(client, "memberpic@example.com", PASSWORD)
    assert client.get(API + "/overview", headers=new, params={"office_id": a}).status_code == 403
    assert client.get(API + "/overview", headers=new, params={"office_id": b}).status_code == 200
    delegated = "delegatepic@example.com"
    request = submit(
        main, email=delegated, operation="delegate", ends=str(today + timedelta(days=1))
    )

    async def lookup():
        async with AsyncSession(engine) as db:
            return await db.scalar(select(User.id).where(User.email == delegated))

    assert not asyncio.run(lookup())
    assert client.post(request, headers=main, json=approve).status_code == 403
    assert client.post(request, headers=admin, json=approve).status_code == 200
    delegate = auth_headers(client, delegated, PASSWORD)
    assert client.get(API + "/overview", headers=delegate).status_code == 200
    assert (
        client.post(
            PIC, headers=delegate, json=body | {"operation": "delegate", "ends": str(today)}
        ).status_code
        == 403
    )
    assert client.get(PIC, headers=delegate).status_code == 200
    from app.client_portal import pic

    with monkeypatch.context() as local:
        local.setattr(pic, "day", lambda office: today + timedelta(days=2))
        assert client.get(API + "/overview", headers=delegate).status_code == 403
    expired = jwt.encode(
        {
            "sub": str(asyncio.run(lookup())),
            "type": "access",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        settings.secret_key,
        algorithm=ALGORITHM,
    )
    assert (
        client.get(API + "/overview", headers={"Authorization": "Bearer " + expired}).status_code
        == 401
    )
    assert (
        client.post(
            url, headers=admin, json={"action": "revoke", "reason": "Offboarding"}
        ).status_code
        == 200
    )
    for actor in (main, delegate):
        assert client.get(API + "/overview", headers=actor).status_code == 401
    assert asyncio.run(count()) == initial
