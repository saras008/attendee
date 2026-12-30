import asyncio
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.policy_versions import record_legacy
from app.models.entities import AttendancePolicy
from tests.conftest import auth_headers, engine, secondary_headers

ROOT = "/api/v1/admin/attendance-policies"


def test_publish_and_independent_review(client, seed, employee, monkeypatch):
    admin = auth_headers(client)
    second = secondary_headers(client, seed, email="reviewer@example.com", roles=["hr_admin"])
    other = secondary_headers(client, seed, email="outside@example.com", roles=["hr_admin"],
                              organization_id=seed["other"].id)
    day = date.today() + timedelta(days=4)

    async def arrange():
        async with AsyncSession(engine) as db:
            base = await db.scalar(select(AttendancePolicy).where(AttendancePolicy.organization_id == seed["org"].id))
            base.effective_from = day - timedelta(days=3)
            await record_legacy(db, base, "Fixture")
            await db.commit()

    asyncio.run(arrange())

    def draft(rules, start):
        result = client.post(ROOT + "/drafts", headers=admin, json=dict(
            code="DEFAULT", name="Policy", reason="Test", effective_from=start.isoformat(), rules=rules))
        assert result.status_code == 201, result.text
        return ROOT + "/versions/" + result.json()["id"]

    def decide(action, actor=admin, replace=True, reason=""):
        return client.post(url + "/decision", headers=actor, json=dict(
            action=action, replace=replace, reason=reason, review_id=review["review_id"]))

    url = draft({"geofence_radius_meters": 200}, day)
    review = client.get(url + "/review", headers=admin).json()
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "policy_publication_orgs", [])
    assert decide("submit").status_code == 403
    monkeypatch.setattr(get_settings(), "policy_publication_orgs", [str(seed["org"].id)])
    assert decide("publish").status_code == 409
    assert decide("submit", replace=False).status_code == 409
    assert decide("submit").json()["approval_status"] == "pending"
    assert client.get(ROOT + "/notices", headers=second).json()
    assert decide("approve").status_code == 403
    assert decide("approve", other).status_code == 404
    assert decide("approve", second).json()["approval_status"] == "approved"
    assert decide("approve", second).status_code == 409
    assert decide("archive", reason="test").status_code == 409
    items = client.get(ROOT + "/catalog", headers=admin).json()["items"]
    assert items[1]["last_day"] == (day - timedelta(days=1)).isoformat()
    url = draft({"geofence_radius_meters": 150}, day + timedelta(days=1))
    review = client.get(url + "/review", headers=admin).json()
    assert decide("publish").json()["status"] == "active"
    url = draft({"allow_offline_submission": True}, day + timedelta(days=2))
    review = client.get(url + "/review", headers=admin).json()
    assert decide("submit").status_code == 200
    assert decide("reject", second).status_code == 422
    assert decide("reject", second, reason="Tidak sesuai").json()["approval_status"] == "rejected"
    previous, current = items[1]["id"], items[0]["id"]
    pdf = ROOT + "/export?kind=pdf&version_id=" + current
    assert client.get(pdf, headers=other).status_code == 404
    assert client.get(pdf, headers=admin).content.startswith(b"%PDF")
    assert client.get(ROOT + "/export?kind=list", headers=admin).content.startswith(b"PK")
    compare = ROOT + f"/export?kind=comparison&version_id={current}&previous_id={previous}"
    assert client.get(compare, headers=second).content.startswith(b"PK")
    assert client.get(ROOT + "/export?kind=audit&organization_id=" + str(seed["org"].id), headers=other).status_code == 403
    audit = client.get(ROOT + "/export?kind=audit", headers=admin).text
    assert "attendance_policy.approve" in audit and "attendance_policy.exported" in audit
    effective = client.get("/api/v1/employees/me/policy/effective?on_date=" + day.isoformat(),
                           headers=employee["headers"])
    assert effective.json()["geofence_radius_meters"] == 200
    url = draft({"geofence_required": False}, day + timedelta(days=3))
    review = client.get(url + "/review", headers=admin).json()
    assert decide("submit").status_code == 200
    assert decide("cancel", second, reason="Batal").status_code == 403
    assert decide("cancel", reason="Batal").json()["approval_status"] == "cancelled"
    assert decide("approve", second).status_code == 409


def test_archive_and_expiry_reminder_once(client, seed, employee, monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from types import SimpleNamespace

    from app.attendance.services import policy_notices
    from app.models.entities import AttendancePolicyVersion as Version

    admin = auth_headers(client)
    org = seed["org"]
    today = datetime.now(ZoneInfo(org.timezone)).date()

    async def arrange():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            old = await db.scalar(select(AttendancePolicy).where(AttendancePolicy.organization_id == org.id))
            old.effective_from = today - timedelta(days=45)
            old.effective_until = today - timedelta(days=10)
            await record_legacy(db, old, "Migration")
            archived = await db.scalar(select(Version).where(Version.organization_id == org.id))
            old.effective_from = today - timedelta(days=9)
            old.effective_until = today + timedelta(days=8)
            await record_legacy(db, old, "Renewal")
            await policy_notices.reminders(db)
            await policy_notices.reminders(db)
            await db.commit()
            return str(archived.id)

    version_id = asyncio.run(arrange())
    notices = client.get(ROOT + "/notices", headers=admin).json()
    assert len(notices) == 1 and "berakhir" in notices[0]["message"]
    endpoint = ROOT + "/versions/" + version_id + "/decision"
    response = client.post(endpoint, headers=admin, json={"action": "archive", "reason": "Selesai"})
    assert response.status_code == 200, response.text
    assert client.get(ROOT + "/catalog", headers=admin).json()["items"][-1]["state"] == "archived"

    sent = []
    settings = SimpleNamespace(device_notifications_enabled=True, policy_push_url="https://push.invalid",
                               policy_push_token="fixture")
    monkeypatch.setattr(policy_notices, "get_settings", lambda: settings)
    monkeypatch.setattr(policy_notices, "send_email", lambda *args: sent.append("email"))

    async def fake_push(self, url, **kwargs):
        assert kwargs["json"]["organization_id"] == str(org.id)
        sent.append("push")
        return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr(policy_notices.httpx.AsyncClient, "post", fake_push)
    from sqlalchemy.ext.asyncio import async_sessionmaker
    monkeypatch.setattr(policy_notices, "AsyncSessionLocal", async_sessionmaker(engine))
    asyncio.run(policy_notices.run())
    asyncio.run(policy_notices.run())
    assert sent == ["email", "push"]
