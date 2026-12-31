from datetime import UTC, datetime

from app.core.exceptions import ConflictError
from app.services import employee_identity, employee_service
from tests.conftest import auth_headers, secondary_headers


def test_review_is_scoped_and_does_not_merge(client, seed):
    admin = auth_headers(client)
    base = "/api/v1/employees"

    def create(org, number, name, **extra):
        return client.post(
            base,
            params={"organization_id": str(org.id)},
            headers=admin,
            json={"employee_number": number, "full_name": name, **extra},
        )

    first = create(seed["org"], "N-1", "Raka Pratama", phone="081234567")
    assert first.status_code == 201 and first.json()["phone"] is None
    audit = client.get("/api/v1/audit-logs", headers=admin, params={"resource_id": first.json()["id"]})
    assert audit.status_code == 200 and audit.json()["items"] and "081234567" not in audit.text
    assert create(seed["other"], "N-1", "Raka Pratama").status_code == 201
    for name in ("RAKA  PRATAMA", "Raka Pratamaa", "Pratama, Raka"):
        warning = create(seed["org"], "N-2", name)
        assert warning.status_code == 409 and warning.json()["code"] == "employee_identity_review"
        assert "081234567" not in warning.text
    second = create(seed["org"], "N-2", "Raka Pratamaa", identity_reviewed=True)
    assert second.status_code == 201 and second.json()["id"] != first.json()["id"]
    assert create(seed["org"], "N-2", "Orang Lain", identity_reviewed=True).status_code == 409
    path = base + "/" + second.json()["id"]
    assert client.patch(path, headers=admin, json={"employee_number": "N-3"}).status_code == 422
    assert client.patch(path, headers=admin, json={"full_name": "Raka Pratama"}).status_code == 409
    assert client.patch(path, headers=admin, json={"employment_status": None}).status_code == 422
    assert client.get(path, headers=admin).json()["employee_number"] == "N-2"


def test_periods_and_rollback(client, seed, employee, monkeypatch):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="hrperiod@primary.example.com", roles=["hr_admin"])
    path = "/api/v1/employees/" + employee["employee_id"]

    def profile():
        response = client.get(path, headers=hr)
        assert response.status_code == 200
        return response.json()

    original = profile()
    assert original["readiness"] == "pending_review"
    assert original["account_status"] == "active"
    assert client.get(path, headers=admin).json()["employment_history"] == []
    assert client.get(path, headers=admin).json()["account_status"] is None

    async def fail(*args, **kwargs):
        raise ConflictError("synthetic audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(employee_service, "log_audit", fail)
        assert (
            client.patch(path, headers=admin, json={"employment_status": "terminated"}).status_code
            == 409
        )
    assert profile() == original
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 200

    for status, date in [("terminated", "2030-03-31"), ("active", "2030-04-01")]:
        when = datetime.fromisoformat(date).replace(tzinfo=UTC)
        monkeypatch.setattr(employee_identity, "utcnow", lambda when=when: when)
        data = {"employment_status": status}
        if status == "active":
            data["hire_date"] = date
        assert client.patch(path, headers=admin, json=data).status_code == 200
    current = profile()
    assert current["id"] == original["id"]
    assert current["account_status"] == "inactive" and current["readiness"] == "missing_account"
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401
    recent, ended = current["employment_history"][:2]
    assert recent["period"] == 2 and recent["hire_date"] == "2030-04-01"
    assert ended["period"] == 1 and ended["employment_status"] == "terminated"
    assert recent["effective_at"].startswith("2030-04-01") and ended["effective_at"].startswith(
        "2030-03-31"
    )
    assert (
        client.patch(
            path,
            headers=admin,
            json={
                "expected_updated_at": original["updated_at"],
                "employment_status": "on_leave",
            },
        ).status_code
        == 409
    )


def test_restricted_status_disables_login(client, employee):
    admin = auth_headers(client)
    path = "/api/v1/employees/" + employee["employee_id"]
    for state in ("suspended", "draft", "archived"):
        result = client.patch(path, headers=admin, json={"employment_status": state})
        assert result.status_code == 200 and result.json()["status"] == "inactive"
        assert (
            client.patch(path + "/status", headers=admin, json={"status": "active"}).status_code
            == 422
        )
        assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401


def test_concurrent_identity_creation_is_serialized(seed):
    import asyncio

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.entities import Employee, EmploymentHistory, User
    from app.permissions.context import TenantContext
    from app.schemas.employee import EmployeeCreate
    from tests.conftest import engine

    async def create(number):
        async with AsyncSession(engine, expire_on_commit=False) as db:
            ctx = TenantContext(user=await db.get(User, seed["admin"].id), roles={"super_admin"})
            try:
                await employee_service.create(
                    db,
                    ctx,
                    seed["org"].id,
                    EmployeeCreate(employee_number=number, full_name="Petugas Serentak"),
                )
                await db.commit()
                return "saved"
            except ConflictError as exc:
                await db.rollback()
                return exc.code

    async def race():
        results = await asyncio.gather(create("CON-1"), create("CON-2"))
        assert sorted(results) == ["employee_identity_review", "saved"]
        async with AsyncSession(engine) as db:
            person = (
                await db.scalars(select(Employee).where(Employee.full_name == "Petugas Serentak"))
            ).one()
            history = (
                await db.scalars(
                    select(EmploymentHistory).where(EmploymentHistory.employee_id == person.id)
                )
            ).one()
            assert history.period == 1

    asyncio.run(race())
