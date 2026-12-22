from datetime import date, timedelta

from tests.conftest import auth_headers

URL = "/api/v1/admin/attendance-policies"


def _payload(office_id=None, code="POL-API"):
    today = date.today()
    return {
        "name": "Kebijakan API",
        "code": code,
        "office_id": office_id,
        "geofence_required": True,
        "biometric_required": False,
        "liveness_required": False,
        "geofence_radius_meters": 100,
        "effective_from": today.isoformat(),
        "effective_until": (today + timedelta(days=30)).isoformat(),
        "status": "active",
    }


def test_admin_can_create_list_and_update_attendance_policy(client, seed):
    headers = auth_headers(client)
    office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=headers,
        json={"name": "Policy Site", "code": "POL-SITE", "latitude": -6.2, "longitude": 106.8},
    ).json()

    created = client.post(URL, headers=headers, json=_payload(office["id"], "POL-SITE-1"))
    assert created.status_code == 201, created.text
    policy_id = created.json()["id"]
    assert created.json()["office_id"] == office["id"]

    listed = client.get(URL, headers=headers, params={"search": "POL-SITE-1"})
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == policy_id for row in listed.json()["items"])

    duplicate = client.post(URL, headers=headers, json=_payload(office["id"], "POL-SITE-1"))
    assert duplicate.status_code == 409, duplicate.text

    updated = client.patch(
        f"{URL}/{policy_id}", headers=headers, json={"status": "inactive"}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "inactive"
