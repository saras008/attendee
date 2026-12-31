from tests.conftest import auth_headers


def _post(client, headers, **overrides):
    body = {"title": "Rapat bulanan", "body": "Hadir pukul 09.00", **overrides}
    return client.post("/api/v1/announcements", json=body, headers=headers)


def test_hr_publishes_org_wide_announcement_visible_to_employee(client, seed, employee):
    admin = auth_headers(client)
    created = _post(client, admin, requires_acknowledgement=True)
    assert created.status_code == 201, created.text
    announcement_id = created.json()["id"]

    inbox = client.get("/api/v1/announcements/me", headers=employee["headers"])
    assert inbox.status_code == 200, inbox.text
    item = next(row for row in inbox.json() if row["id"] == announcement_id)
    assert item["read_at"] is None and item["acknowledged_at"] is None


def test_read_and_acknowledge_are_recorded_and_idempotent(client, seed, employee):
    admin = auth_headers(client)
    announcement_id = _post(client, admin, requires_acknowledgement=True).json()["id"]
    headers = employee["headers"]

    first_read = client.post(f"/api/v1/announcements/{announcement_id}/read", headers=headers)
    second_read = client.post(f"/api/v1/announcements/{announcement_id}/read", headers=headers)
    assert first_read.status_code == 200 and second_read.status_code == 200, second_read.text
    assert second_read.json()["read_at"] == first_read.json()["read_at"]

    ack = client.post(f"/api/v1/announcements/{announcement_id}/acknowledge", headers=headers)
    assert ack.status_code == 200, ack.text
    assert ack.json()["acknowledged_at"] is not None

    stats = next(row for row in client.get("/api/v1/announcements", headers=admin).json() if row["id"] == announcement_id)
    assert (stats["recipient_count"], stats["read_count"], stats["acknowledged_count"]) == (1, 1, 1)


def test_acknowledge_rejected_when_not_required(client, seed, employee):
    admin = auth_headers(client)
    announcement_id = _post(client, admin, requires_acknowledgement=False).json()["id"]

    response = client.post(f"/api/v1/announcements/{announcement_id}/acknowledge", headers=employee["headers"])
    assert response.status_code == 422, response.text


def test_past_expiry_is_rejected(client, seed, employee):
    admin = auth_headers(client)
    response = _post(client, admin, expires_at="2001-01-01T00:00:00Z")
    assert response.status_code == 422, response.text


def test_announcement_reaches_notification_bell_with_chosen_scope(client, seed, employee):
    admin = auth_headers(client)

    org_wide = _post(
        client, admin,
        title="Pengumuman seluruh kantor",
        body="Libur bersama.",
        notify_scope="organization",
    )
    assert org_wide.status_code == 201, org_wide.text

    site_scoped = _post(
        client, admin,
        title="Pengumuman site saja",
        body="Lobby ditutup.",
        office_id=employee["office_id"],
        notify_scope="site",
    )
    assert site_scoped.status_code == 201, site_scoped.text

    without_bell = _post(
        client, admin,
        title="Tanpa lonceng",
        body="Info internal.",
        notify_scope="none",
    )
    assert without_bell.status_code == 201, without_bell.text

    notifications = client.get(
        "/api/v1/guard/notifications", headers=employee["headers"]
    ).json()["items"]
    titles = {item["title"] for item in notifications}
    assert "Pengumuman seluruh kantor" in titles
    assert "Pengumuman site saja" in titles
    assert "Tanpa lonceng" not in titles

    by_title = {item["title"]: item for item in notifications}
    assert by_title["Pengumuman seluruh kantor"]["office_id"] is None
    assert by_title["Pengumuman site saja"]["office_id"] == employee["office_id"]
    assert by_title["Pengumuman site saja"]["resource_type"] == "announcement"


def test_notification_scope_must_match_audience(client, seed, employee):
    admin = auth_headers(client)
    invalid_site = _post(client, admin, notify_scope="site")
    assert invalid_site.status_code == 422, invalid_site.text
    invalid_org = _post(
        client, admin,
        office_id=employee["office_id"],
        notify_scope="organization",
    )
    assert invalid_org.status_code == 422, invalid_org.text


def test_employee_cannot_publish_announcement(client, seed, employee):
    response = _post(client, employee["headers"])
    assert response.status_code == 403, response.text


def test_older_required_announcement_remains_reachable(client, seed, employee):
    admin = auth_headers(client)
    older = _post(client, admin, requires_acknowledgement=True).json()
    _post(client, admin, title="Informasi baru")
    for path, headers in [("/me", employee["headers"]), ("", admin)]:
        page = client.get(f"/api/v1/announcements{path}?limit=1&offset=1", headers=headers)
        assert [row["id"] for row in page.json()] == [older["id"]]
