import asyncio
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Organization, UserRole
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_tenant_isolation import _office

SUMMARY = "/api/v1/admin/dashboard/summary"
PERMISSIONS = "/api/v1/auth/permissions"


def test_employee_direct_dashboard_denied(client, employee):
    headers = employee["headers"]
    assert client.get(PERMISSIONS, headers=headers).json()["permissions"]["dashboard.read"] is False
    for path in (SUMMARY, "/api/v1/admin/dashboard", "/api/v1/reports/attendance/export"):
        assert client.get(path, headers=headers).status_code == 403


def test_mixed_scope_and_live_revocation(client, seed):
    a, b = seed["org"].id, seed["other"].id
    allowed = _office(client, seed, "A1")
    blocked = _office(client, seed, "A2")
    audit_site = _office(client, seed, "B1", b)
    other_site = _office(client, seed, "B2", b)
    headers = secondary_headers(client, seed, email="mixed@example.com", roles=["supervisor"])
    uid = UUID(client.get(PERMISSIONS, headers=headers).json()["user_id"])

    async def grant():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            c = Organization(name="Third", code="THIRD", timezone="Asia/Jayapura")
            db.add(c)
            supervisor = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
            supervisor.office_id = UUID(allowed["id"])
            db.add(UserRole(user_id=uid, role_id=seed["roles"]["auditor"].id,
                            organization_id=b, office_id=UUID(audit_site["id"])))
            await db.commit()
            return c.id

    async def revoke(org):
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await db.execute(delete(UserRole).where(UserRole.user_id == uid, UserRole.organization_id == org))
            await db.commit()

    c = asyncio.run(grant())

    def read(org, site=None):
        params = {"organization_id": str(org), "section": "live"}
        if site:
            params["office_id"] = site["id"]
        return client.get(SUMMARY, headers=headers, params=params)

    response = read(a, allowed)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    for url in ("/api/v1/admin/dashboard", "/api/v1/reports/attendance", "/api/v1/reports/attendance/export",
                "/api/v1/reports/operations"):
        assert client.get(url, headers=headers, params={"office_id": blocked["id"]}).status_code == 403
        assert client.get(url, headers=headers, params={"organization_id": str(c)}).status_code == 403
    assert read(a, blocked).status_code == 403
    assert read(b, audit_site).status_code == 200
    assert read(b, other_site).status_code == 403
    assert read(c).status_code == 403
    legacy = client.get("/api/v1/admin/dashboard", headers=headers)
    assert legacy.status_code == 200
    assert blocked["id"] not in legacy.text and audit_site["id"] not in legacy.text
    path = "/api/v1/offices/" + audit_site["id"]
    assert client.patch(path, headers=headers, json={"name": "Changed"}).status_code == 403
    assert client.get(path, headers=auth_headers(client)).json()["name"] == "B1"
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403
    assert client.get(PERMISSIONS, headers=headers).json()["permissions"]["audit.read"] is False
    asyncio.run(revoke(b))
    assert read(b, audit_site).status_code == 403
    assert read(a, allowed).status_code == 200
    asyncio.run(revoke(a))
    assert read(a, allowed).status_code == 403


def test_dashboard_action_matrix():
    from types import SimpleNamespace
    from uuid import uuid4

    from app.permissions.context import RoleGrantInfo, TenantContext
    from app.phase6.report_modes import report_permissions

    org, site = uuid4(), uuid4()
    # Dashboard, manage assigned employee, report export, personal detail, governance.
    expected = {
        "super_admin":   (True, True, True, True, True),
        "hr_admin":      (True, True, True, True, False),
        "office_admin":  (True, True, True, True, False),
        "supervisor":    (True, False, True, True, False),
        "auditor":       (True, False, True, True, False),
        "bujp_admin":    (True, True, True, True, False),
        "squad_leader":  (True, True, False, False, False),
        "korlap":        (True, True, False, True, False),
        "client_viewer": (False, False, True, False, False),
        "employee":      (False, False, False, False, False),
    }
    for role, actions in expected.items():
        scoped = role in {"office_admin", "bujp_admin", "squad_leader", "korlap", "supervisor"}
        ctx = TenantContext(user=SimpleNamespace(id=uuid4(), organization_id=org), roles={role},
                            grants=[RoleGrantInfo(role, org, site if scoped else None)])
        rights = report_permissions(ctx)
        assert (ctx.can_read_dashboard, ctx.can_manage_employee(org, {site}), rights["reports.export"],
                rights["reports.personal_detail"], rights["reports.governance"]) == actions, role
        if scoped:
            assert not ctx.can_manage_employee(org, {uuid4()})
        if role != "super_admin":
            assert not ctx.can_manage_employee(uuid4(), {site})
