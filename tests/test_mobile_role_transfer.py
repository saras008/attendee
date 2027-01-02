"""A supervisor with a previously open mobile dialog loses authority immediately."""

from tests.conftest import secondary_headers
from tests.test_leave_api import _create, _employee_with_account


def test_manager_change_during_review(client, seed):
    original, replacement = [
        _employee_with_account(client, seed, number=number, roles=["supervisor"])
        for number in ("MOBILE-FIRST", "MOBILE-NEXT")
    ]
    staff = _employee_with_account(
        client, seed, number="MOBILE-STAFF", roles=["employee"], manager_id=original["id"]
    )
    path = "/api/v1/leave/requests"
    day = "2031-03-04"
    created = _create(client, staff["headers"], day, day, leave_type="sick")
    assert created.status_code == 201
    request_id = created.json()["id"]

    def visible(actor):
        response = client.get(path, headers=actor["headers"])
        assert response.status_code == 200
        return [item for item in response.json() if item["id"] == request_id]

    def approve(actor):
        return client.post(f"{path}/{request_id}/approve", headers=actor["headers"])

    assert visible(staff)[0]["is_own_request"] and not visible(staff)[0]["can_decide"]
    assert visible(original)[0]["can_decide"]
    assert not visible(replacement)
    assert approve(staff).status_code == 403
    hr = secondary_headers(
        client, seed, email="mobile-transfer-hr@primary.example.com", roles=["hr_admin"]
    )
    updated = client.patch(
        f"/api/v1/employees/{staff['id']}", headers=hr, json={"manager_id": replacement["id"]}
    )
    assert updated.status_code == 200
    assert approve(original).status_code == 403
    assert not visible(original)
    assert visible(replacement)[0]["can_decide"]
    assert approve(replacement).status_code == 200
    assert not visible(replacement)[0]["can_decide"]
    assert approve(replacement).status_code == 403
    assert [row["review_stage"] for row in visible(staff)] == ["hr"]
