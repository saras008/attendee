from uuid import uuid4

from tests.conftest import auth_headers


def _payload(code: str) -> dict:
    return {
        "name": "Shift Uji",
        "code": code,
        "start_time": "07:00:00",
        "end_time": "15:00:00",
        "crosses_midnight": False,
        "break_duration_minutes": 60,
        "grace_period_minutes": 15,
        "status": "active",
    }


def test_admin_can_create_list_and_update_shift(client, seed):
    headers = auth_headers(client)
    code = f"UTS{uuid4().hex[:6].upper()}"

    created = client.post("/api/v1/admin/shifts", headers=headers, json=_payload(code))
    assert created.status_code == 201, created.text
    shift_id = created.json()["id"]

    listed = client.get("/api/v1/admin/shifts", headers=headers, params={"search": code})
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == shift_id for row in listed.json()["items"])

    duplicate = client.post("/api/v1/admin/shifts", headers=headers, json=_payload(code))
    assert duplicate.status_code == 409, duplicate.text

    updated = client.patch(
        f"/api/v1/admin/shifts/{shift_id}", headers=headers, json={"status": "inactive"}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "inactive"


def test_employee_cannot_create_shift(client, seed, employee):
    response = client.post(
        "/api/v1/admin/shifts",
        headers=employee["headers"],
        json=_payload(f"EMP{uuid4().hex[:6].upper()}"),
    )
    assert response.status_code == 403, response.text
