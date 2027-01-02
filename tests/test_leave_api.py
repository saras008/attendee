import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import LeaveAbsence
from tests.conftest import ADMIN_PASSWORD, auth_headers, engine, secondary_headers


def _create(client, headers, start, end, leave_type="annual"):
    return client.post(
        "/api/v1/leave/requests",
        json={"leave_type": leave_type, "start_date": start, "end_date": end, "reason": "test"},
        headers=headers,
    )


def _employee_with_account(client, seed, *, number, roles, manager_id=None, hire_date=None, office_id=None):
    email = f"{number.lower()}@primary.example.com"
    org_id = str(seed["org"].id)
    admin = auth_headers(client)
    body = {"employee_number": number, "full_name": number, "email": email}
    if office_id:
        body["office_ids"]=[office_id]
    if manager_id:
        body["manager_id"] = manager_id
    if hire_date:
        body["hire_date"] = hire_date
    created = client.post(f"/api/v1/employees?organization_id={org_id}", headers=admin, json=body)
    assert created.status_code == 201, created.text
    employee_id = created.json()["id"]
    account = client.post(
        f"/api/v1/employees/{employee_id}/account", headers=admin,
        json={"email": email, "password": ADMIN_PASSWORD,
              "roles": [{"name": role, "organization_id": org_id, "office_id": office_id if role=="squad_leader" else None} for role in roles]},
    )
    assert account.status_code == 200, account.text
    return {"id": employee_id, "headers": auth_headers(client, email)}


def test_leave_request_lifecycle_updates_balance_after_approval(client, seed, employee):
    supervisor = _employee_with_account(client, seed, number="LEAVE-CLEANING-SPV", roles=["supervisor"])
    report = _employee_with_account(
        client, seed, number="LEAVE-CLEANING-RPT", roles=["employee"],
    )
    hr = secondary_headers(client, seed, email="leave-hr@primary.example.com", roles=["hr_admin"])
    permissions_url = "/api/v1/auth/permissions"
    original_service_type = client.get(permissions_url, headers=supervisor["headers"]).json()["service_type"]
    assert original_service_type == "security"
    for account, changes in [
        (supervisor, {"service_line": "cleaning"}),
        (report, {"service_line": "cleaning", "manager_id": supervisor["id"]}),
    ]:
        updated = client.patch(f"/api/v1/employees/{account['id']}", headers=hr, json=changes)
        assert updated.status_code == 200, updated.text
        assert updated.json()["service_line"] == "cleaning"
        permissions = client.get(permissions_url, headers=account["headers"]).json()
        assert permissions["service_type"] == "cleaning"
        assert ("supervisor" in permissions["roles"]) == (account is supervisor)
    assert client.get(permissions_url, headers=employee["headers"]).json()["service_type"] == original_service_type
    headers = report["headers"]
    created = _create(client, headers, "2031-01-10", "2031-01-12")
    assert created.status_code == 201, created.text
    assert created.json()["days"] == 3 and created.json()["status"] == "pending"
    assert created.json()["review_stage"] == "supervisor"
    assert created.json()["is_own_request"] is True
    assert created.json()["can_decide"] is False
    summary_url = "/api/v1/admin/dashboard/summary"
    team_queue = client.get(summary_url, headers=supervisor["headers"]).json()["leave_queue"]
    assert [(item["id"], item["stage"]) for item in team_queue] == [(created.json()["id"], "supervisor")]
    assert (team_queue[0]["start_date"], team_queue[0]["end_date"]) == ("2031-01-10", "2031-01-12")
    assert client.get(summary_url, headers=hr).json()["leave_queue"] == []

    balance = client.get("/api/v1/leave/balances?year=2031", headers=headers).json()
    assert (balance["annual_quota_days"], balance["pending_days"], balance["remaining_days"]) == (12, 3, 9)

    admin = auth_headers(client)
    notifications = client.get("/api/v1/guard/notifications", headers=admin).json()
    assert any(
        item["resource_type"] == "leave_request"
        and item["resource_id"] == created.json()["id"]
        and item["notification_type"] == "leave_request"
        for item in notifications["items"]
    )
    url = f"/api/v1/leave/requests/{created.json()['id']}"
    async def absence_count():
        async with AsyncSession(engine) as db:
            return await db.scalar(select(func.count(LeaveAbsence.id)).where(
                LeaveAbsence.external_reference == created.json()["id"],
            ))
    assert client.post(f"{url}/approve", headers=hr).status_code == 409
    assert client.get("/api/v1/leave/requests?review_stage=hr", headers=hr).json() == []
    forwarded = client.post(f"{url}/approve", headers=supervisor["headers"], json={"note": "Jadwal sudah disepakati"})
    assert forwarded.status_code == 200, forwarded.text
    assert forwarded.json()["status"] == "pending" and forwarded.json()["review_stage"] == "hr"
    assert forwarded.json()["supervisor_note"] == "Jadwal sudah disepakati"
    assert forwarded.json()["can_decide"] is False
    assert asyncio.run(absence_count()) == 0
    assert client.post(f"{url}/approve", headers=supervisor["headers"]).status_code == 403
    waiting = client.get("/api/v1/leave/requests?review_stage=hr", headers=hr).json()
    assert len(waiting) == 1 and waiting[0]["can_decide"] is True
    hr_queue = client.get(summary_url, headers=hr).json()["leave_queue"]
    assert [(item["id"], item["stage"]) for item in hr_queue] == [(created.json()["id"], "hr")]
    assert client.get(summary_url, headers=supervisor["headers"]).json()["leave_queue"] == []
    balance = client.get("/api/v1/leave/balances?year=2031", headers=headers).json()
    assert (balance["used_days"], balance["pending_days"], balance["remaining_days"]) == (0, 3, 9)
    approved = client.post(f"{url}/approve", json={"note": "ok"}, headers=hr)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["review_stage"] is None
    assert approved.json()["decision_note"] == "ok"
    assert asyncio.run(absence_count()) == 1
    assert client.post(f"{url}/approve", headers=hr).status_code == 409
    assert asyncio.run(absence_count()) == 1

    balance = client.get("/api/v1/leave/balances?year=2031", headers=headers).json()
    assert (balance["used_days"], balance["pending_days"], balance["remaining_days"]) == (3, 0, 9)
    notifications = client.get("/api/v1/guard/notifications", headers=admin).json()
    request_notifications = [
        item for item in notifications["items"]
        if item["resource_id"] == created.json()["id"]
    ]
    assert any(item["notification_type"] == "leave_request" and item["acknowledged_at"] for item in request_notifications)
    assert any(item["notification_type"] == "leave_decision" and item["payload"]["status"] == "approved" for item in request_notifications)


def test_annual_leave_cannot_exceed_quota(client, seed, employee):
    response = _create(client, employee["headers"], "2031-01-01", "2031-01-13")
    assert response.status_code == 422, response.text


def test_overlapping_leave_request_is_rejected(client, seed, employee):
    headers = employee["headers"]
    assert _create(client, headers, "2031-02-01", "2031-02-03").status_code == 201
    assert _create(client, headers, "2031-02-03", "2031-02-04").status_code == 409


def test_employee_cannot_approve_own_request_and_can_cancel_pending(client, seed, employee):
    headers = employee["headers"]
    leave_id = _create(client, headers, "2031-03-01", "2031-03-01", leave_type="sick").json()["id"]

    assert client.post(f"/api/v1/leave/requests/{leave_id}/approve", headers=headers).status_code == 403

    cancelled = client.post(f"/api/v1/leave/requests/{leave_id}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert not cancelled.json()["can_cancel"]
    assert client.post(f"/api/v1/leave/requests/{leave_id}/cancel", headers=headers).status_code == 409


def test_leave_routes_require_authentication(client, seed):
    assert client.get("/api/v1/leave/types").status_code == 401


def test_new_hire_annual_quota_is_prorated_by_remaining_days(client, seed, employee):
    # Hired 2031-07-01: 184 of 365 remaining days -> floor(12 * 184 / 365) = 6 days.
    new_hire = _employee_with_account(client, seed, number="LEAVE-NEW", roles=["employee"], hire_date="2031-07-01")
    headers = new_hire["headers"]

    balance = client.get("/api/v1/leave/balances?year=2031", headers=headers).json()
    assert balance["annual_quota_days"] == 6
    assert balance["quota_basis"] == "prorated"
    assert _create(client, headers, "2031-08-01", "2031-08-07").status_code == 422
    assert _create(client, headers, "2031-08-01", "2031-08-06").status_code == 201


def test_supervisor_decides_only_for_direct_reports(client, seed, employee):
    supervisor = _employee_with_account(client, seed, number="LEAVE-SPV", roles=["supervisor"])
    report = _employee_with_account(
        client, seed, number="LEAVE-RPT", roles=["employee"], manager_id=supervisor["id"],
    )
    report_leave = _create(client, report["headers"], "2031-04-01", "2031-04-01", leave_type="sick").json()["id"]
    other_leave = _create(client, employee["headers"], "2031-04-02", "2031-04-02", leave_type="sick").json()["id"]

    spv_headers = supervisor["headers"]
    assert client.post(f"/api/v1/leave/requests/{other_leave}/approve", headers=spv_headers).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{report_leave}/approve", headers=spv_headers).status_code == 200

    visible = {item["id"] for item in client.get("/api/v1/leave/requests", headers=spv_headers).json()}
    assert report_leave in visible and other_leave not in visible


def test_squad_leader_decides_leave_only_for_direct_reports(client, seed, employee):
    danru = _employee_with_account(client, seed, number="LEAVE-DANRU", roles=["squad_leader"], office_id=employee["office_id"])
    report = _employee_with_account(
        client, seed, number="LEAVE-DANRU-RPT", roles=["employee"], manager_id=danru["id"], office_id=employee["office_id"],
    )
    report_leave = _create(client, report["headers"], "2031-05-01", "2031-05-01", leave_type="sick").json()["id"]
    other_leave = _create(client, employee["headers"], "2031-05-02", "2031-05-02", leave_type="sick").json()["id"]

    danru_headers = danru["headers"]
    assert client.post(f"/api/v1/leave/requests/{other_leave}/approve", headers=danru_headers).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{report_leave}/approve", headers=danru_headers).status_code == 200

    visible = {item["id"]: item for item in client.get("/api/v1/leave/requests", headers=danru_headers).json()}
    assert report_leave in visible and other_leave not in visible
    assert visible[report_leave]["employee_name"]
    assert visible[report_leave]["review_stage"] == "hr"

    cancelled = client.post(f"/api/v1/leave/requests/{report_leave}/cancel", headers=report["headers"])
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"


def test_supervisor_rejection_and_missing_manager_do_not_enter_hr_queue(client, seed, employee):
    supervisor = _employee_with_account(client, seed, number="LEAVE-REJECT-SPV", roles=["supervisor"])
    report = _employee_with_account(
        client, seed, number="LEAVE-REJECT-RPT", roles=["employee"], manager_id=supervisor["id"],
    )
    leave_id = _create(client, report["headers"], "2031-06-01", "2031-06-02").json()["id"]
    rejected = client.post(f"/api/v1/leave/requests/{leave_id}/reject", headers=supervisor["headers"],
                           json={"note": "Belum ada pengganti"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["decision_note"] == "Belum ada pengganti"

    unassigned = _create(client, employee["headers"], "2031-06-01", "2031-06-02")
    assert unassigned.status_code == 201 and unassigned.json()["has_supervisor"] is False
    admin = auth_headers(client)
    assert client.get("/api/v1/leave/requests?review_stage=hr", headers=admin).json() == []
    assert client.post(f"/api/v1/leave/requests/{unassigned.json()['id']}/approve", headers=admin).status_code == 409


def test_only_hr_and_admins_can_create_accounts(client, seed, employee):
    supervisor_headers = secondary_headers(client, seed, email="spv.akun@primary.example.com", roles=["supervisor"])
    target = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        json={"employee_number": "AKUN-TARGET", "full_name": "Akun Target", "email": "akun.target@primary.example.com"},
    ).json()
    payload = {"email": "akun.target@primary.example.com", "password": ADMIN_PASSWORD, "roles": [{"name": "employee", "organization_id": str(seed["org"].id)}]}
    url = f"/api/v1/employees/{target['id']}/account"
    assert client.post(url, headers=supervisor_headers, json=payload).status_code == 403

    hr = secondary_headers(client, seed, email="hr.akun@primary.example.com", roles=["hr_admin"])
    assert client.post(url, headers=hr, json=payload).status_code == 200


def test_leave_offset_and_server_cancellation(client, seed, employee):
    headers = employee["headers"]
    first = _create(client, headers, "2031-03-01", "2031-03-01", "sick").json()
    second = _create(client, headers, "2031-03-03", "2031-03-03", "sick").json()
    assert first["can_cancel"]
    url = "/api/v1/leave/requests?limit=1"
    assert client.get(url, headers=headers).json()[0]["id"] == second["id"]
    assert client.get(url + "&offset=1", headers=headers).json()[0]["id"] == first["id"]
    assert client.get(url + "&offset=2", headers=headers).json() == []


def test_cross_year_quota_checks_each_year_and_releases_on_cancel(client, seed, employee):
    headers = employee["headers"]

    def remaining(year):
        return client.get(f"/api/v1/leave/balances?year={year}", headers=headers).json()["remaining_days"]

    assert _create(client, headers, "2031-01-01", "2031-01-11").status_code == 201
    request = _create(client, headers, "2031-12-31", "2032-01-02")
    assert request.status_code == 201, request.text
    assert request.json()["days"] == 3
    assert (remaining(2031), remaining(2032)) == (0, 10)
    url = f"/api/v1/leave/requests/{request.json()['id']}/cancel"
    assert client.post(url, headers=headers).status_code == 200
    assert (remaining(2031), remaining(2032)) == (1, 12)
    assert _create(client, headers, "2032-03-01", "2032-03-11").status_code == 201
    rejected = _create(client, headers, "2031-12-31", "2032-01-02")
    assert rejected.status_code == 422 and "2032" in rejected.text
    assert (remaining(2031), remaining(2032)) == (1, 1)


def test_late_sick_receipt_without_auto_approval(client, seed, employee):
    own = employee["headers"]
    hr = secondary_headers(client, seed, email="receipt@example.com", roles=["hr_admin"])
    foreign = secondary_headers(
        client, seed, email="foreignreceipt@example.com", roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    item = _create(client, own, "2031-04-20", "2031-04-20", "sick").json()
    assert item["sick_received_at"] is None and not item["can_receive_sick_proof"]
    path = "/api/v1/leave/requests/" + item["id"]
    receipt = path + "/proof-received"
    assert client.post(receipt, headers=own).status_code == 403
    assert client.post(receipt, headers=foreign).status_code == 404
    assert client.get(path, headers=hr).json()["can_receive_sick_proof"]
    updated = client.post(receipt, headers=hr).json()
    assert updated["sick_received_at"] and updated["status"] == "pending"
    assert client.post(receipt, headers=hr).status_code == 403
    assert client.get(path, headers=own).json()["sick_received_at"] == updated["sick_received_at"]
