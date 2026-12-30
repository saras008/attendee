from datetime import date, timedelta

from tests.conftest import auth_headers, secondary_headers

URL = "/api/v1/admin/attendance-policies"


def test_versioned_preview_and_scope(client, seed):
    headers = auth_headers(client)
    today = date.today().isoformat()
    org = seed["org"].id
    office = client.post(
        f"/api/v1/offices?organization_id={org}", headers=headers,
        json={"name": "Site", "code": "TEST", "latitude": -6.2, "longitude": 106.8},
    ).json()["id"]
    position = client.post(
        f"/api/v1/positions?organization_id={org}", headers=headers,
        json={"name": "Security", "code": "SEC"},
    ).json()["id"]

    def draft(code, rules, **scope):
        data = dict(code=code, name=code, reason="Test", effective_from=today, rules=rules, **scope)
        return client.post(URL + "/drafts", headers=headers, json=data)

    query = dict(office_id=office, position_id=position, on_date=today)

    def preview(*versions):
        return client.post(URL + "/preview", headers=headers, json={**query, "draft_ids": versions})

    legacy = preview().json()
    assert legacy["rules"]["biometric_required"] is False
    assert legacy["rules"]["allow_offline_submission"] is True
    base = draft("BASE", {}).json()
    site = draft("SITE", {"geofence_radius_meters": 250}, office_id=office, effective_until=today).json()
    job = draft("JOB", {"grace_period_minutes": 0, "liveness_required": False},
                office_id=office, position_id=position).json()
    assert site["rules"] == {"geofence_radius_meters": 250}
    result = preview(base["id"], site["id"], job["id"]).json()
    assert result["rules"]["grace_period_minutes"] == 0
    assert result["rules"]["liveness_required"] is False
    assert result["rules"]["biometric_required"] is True
    assert result["rules"]["allow_offline_submission"] is False
    assert result["sources"]["biometric_required"]["scope"] == "organization"
    assert result["sources"]["geofence_radius_meters"]["scope"] == "office"
    assert result["sources"]["grace_period_minutes"]["scope"] == "position"
    assert preview().json() == legacy
    replacement = draft(legacy["sources"]["grace_period_minutes"]["code"], {})
    assert replacement.json()["version"] == 2
    assert preview(replacement.json()["id"]).json()["rules"]["biometric_required"] is True
    assert preview().json() == legacy
    new = draft("job", {}, office_id=office, position_id=position).json()
    assert new["version"] == 2 and new["series_id"] == job["series_id"]
    assert preview(new["id"], job["id"]).status_code == 409
    history = client.get(URL + "/versions?code=job", headers=headers).json()
    assert history == [new, job]
    assert draft("JOB", {}).status_code == 409
    assert draft("BAD", {}, position_id=position).status_code == 422
    assert draft("BAD", {}, effective_until=today).status_code == 422
    assert draft("BAD", {"unknown_rule": True}).status_code == 422
    query["on_date"] = (date.today() + timedelta(days=1)).isoformat()
    assert preview(site["id"]).status_code == 422
    other = secondary_headers(client, seed, email="hr@other.example.com", roles=["hr_admin"],
                              organization_id=seed["other"].id)
    assert client.get(URL + "/versions?code=JOB", headers=other).json() == []
    assert client.post(URL + "/drafts", headers=other, json={
        "name": "Cross", "code": "CROSS", "effective_from": today, "reason": "Test",
        "office_id": office, "position_id": position,
    }).status_code == 422
    assert client.post(URL + "/preview", headers=other, json=query).status_code == 422
    assert client.get(f"{URL}/versions?code=JOB&organization_id={org}", headers=other).status_code == 403


def test_legacy_edits_preserve_history(client, seed):
    headers = auth_headers(client)
    policy = client.post(URL, headers=headers, json={
        "code": "OLD", "name": "Old", "effective_from": "2025-01-01",
        "effective_until": "2026-01-01", "biometric_required": False,
    }).json()
    changed = client.patch(f"{URL}/{policy['id']}", headers=headers, json={"grace_period_minutes": 0})
    assert changed.status_code == 200
    latest, first = client.get(URL + "/versions?code=OLD", headers=headers).json()
    assert first["version"] == 1 and first["needs_review"]
    assert first["rules"]["grace_period_minutes"] == 10
    assert latest["version"] == 2 and latest["rules"]["grace_period_minutes"] == 0
