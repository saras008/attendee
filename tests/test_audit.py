from tests.conftest import auth_headers, secondary_headers


def test_audit_event_created(client, seed):
    headers = auth_headers(client)
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}", headers=headers,
        json={"name": "HQ", "code": "HQ", "latitude": -6.2, "longitude": 106.8},
    )
    assert response.status_code == 201
    logs = client.get(
        "/api/v1/audit-logs", headers=headers, params={"action": "office.created"}
    )
    assert logs.status_code == 200, logs.text
    body = logs.json()
    assert body["total"] == 1
    event = body["items"][0]
    assert event["resource_type"] == "office"
    assert event["after_data"]["code"] == "HQ"
    assert event["actor_id"] == str(seed["admin"].id)


def test_sensitive_values_not_logged(client, seed):
    headers = auth_headers(client)
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}", headers=headers,
        json={"employee_number": "AUD-1", "full_name": "Audit User", "email": "aud@primary.example.com"},
    ).json()
    response = client.post(
        f"/api/v1/employees/{employee['id']}/account", headers=headers,
        json={"email": "aud@primary.example.com", "password": "Super-Secret-123!",
              "roles": [{"name": "employee"}]},
    )
    assert response.status_code == 200
    logs = client.get(
        "/api/v1/audit-logs", headers=headers, params={"action": "account.created"}
    ).json()
    serialized = str(logs)
    assert "Super-Secret-123!" not in serialized
    assert "password_hash" not in serialized


def test_auditor_can_read_audit_logs(client, seed):
    headers = secondary_headers(client, seed, email="reader@primary.example.com", roles=["auditor"])
    response = client.get("/api/v1/audit-logs", headers=headers)
    assert response.status_code == 200, response.text
    assert "items" in response.json()


def test_audit_logs_are_org_scoped(client, seed):
    headers = secondary_headers(client, seed, email="scoped.auditor@primary.example.com", roles=["auditor"])
    response = client.get(
        "/api/v1/audit-logs", headers=headers, params={"organization_id": str(seed["other"].id)}
    )
    assert response.status_code == 403


def test_patrol_audit_resolves_checkpoint_reference_label(client, seed, employee):
    headers = auth_headers(client)
    route = client.post(
        "/api/v1/guard/routes",
        headers=headers,
        json={"office_id": employee["office_id"], "code": "AUDIT-R", "name": "Rute Audit"},
    )
    checkpoint = client.post(
        "/api/v1/guard/checkpoints",
        headers=headers,
        json={
            "office_id": employee["office_id"],
            "name": "Lobby Utama",
            "code": "LOBBY-01",
            "qr_token": "audit-lobby-token",
            "latitude": -6.2,
            "longitude": 106.8,
        },
    )
    assert route.status_code == 201, route.text
    assert checkpoint.status_code == 201, checkpoint.text

    logs = client.get(
        "/api/v1/audit-logs",
        headers=headers,
        params={"action": "guard.checkpoint_created"},
    ).json()
    assert logs["items"][0]["resource_label"] == "Lobby Utama (LOBBY-01)"


def test_denied_export_has_safe_correlated_audit(client, seed):
    import asyncio
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession
    from app.models.entities import AuditLog
    from tests.conftest import engine

    headers = secondary_headers(client, seed, email="restricted@example.com", roles=["hr_admin"])
    response = client.get("/api/v1/reports/attendance/export",
                          headers={**headers, "X-Request-ID": "private-input"},
                          params={"organization_id": str(seed["other"].id), "document": "hidden-data"})
    assert response.status_code == 403
    request_id = response.headers["X-Request-ID"]
    assert request_id != "private-input"

    async def read():
        async with AsyncSession(engine) as db:
            return (await db.scalars(select(AuditLog).where(AuditLog.action == "security.export_denied"))).one()
    event = asyncio.run(read())
    assert event.actor_id and event.organization_id == seed["org"].id
    assert event.metadata_json["request_id"] == request_id
    assert event.metadata_json["status"] == 403
    items = client.get("/api/v1/audit-logs", headers=auth_headers(client), params={"request_id": request_id}).json()["items"]
    assert len(items) == 1 and items[0]["request_id"] == request_id
    assert items[0]["category"] == "security" and items[0]["result"] == "denied"
    assert event.before_data is None and event.after_data is None
    assert not any(value in str(event.metadata_json) for value in (
        "hidden-data", "private-input", headers["Authorization"], str(seed["other"].id)))
