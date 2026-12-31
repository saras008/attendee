from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from tests.conftest import auth_headers

URL = "/api/v1/site-clients"


def _today():
    return datetime.now(ZoneInfo("Asia/Jakarta")).date()


def _payload(**overrides):
    today = _today()
    body = {
        "site_name": "Gedung Sudirman",
        "client_name": "PT Maju Bersama",
        "region": "Jakarta Pusat",
        "latitude": -6.2,
        "longitude": 106.8,
        "geofence_radius": 100,
        "service_line": "security",
        "contract_start_date": today.isoformat(),
        "contract_end_date": (today + timedelta(days=365)).isoformat(),
        **overrides,
    }
    return body


def test_create_site_client_creates_site_client_and_contract(client, seed):
    admin = auth_headers(client)
    created = client.post(URL, json=_payload(), headers=admin)
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["site_name"] == "Gedung Sudirman"
    assert row["client_name"] == "PT Maju Bersama"
    assert row["contract_status"] == "aktif"
    assert row["region"] == "Jakarta Pusat"

    listing = client.get(URL, headers=admin)
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["total"] == 1
    assert body["kpis"]["site_count"] == 1
    assert body["kpis"]["active_client_count"] == 1
    assert body["regions"] == ["Jakarta Pusat"]


def test_second_site_reuses_existing_client(client, seed):
    admin = auth_headers(client)
    assert client.post(URL, json=_payload(), headers=admin).status_code == 201
    second = client.post(
        URL, json=_payload(site_name="Gudang Cakung", region="Jakarta Timur"), headers=admin,
    )
    assert second.status_code == 201, second.text

    body = client.get(URL, headers=admin).json()
    assert body["kpis"]["site_count"] == 2
    assert body["kpis"]["active_client_count"] == 1


def test_expiring_contract_is_flagged_and_filterable(client, seed):
    admin = auth_headers(client)
    expiring = _payload(
        site_name="Pabrik Bekasi", region="Bekasi",
        contract_end_date=(_today() + timedelta(days=10)).isoformat(),
    )
    assert client.post(URL, json=expiring, headers=admin).status_code == 201
    assert client.post(URL, json=_payload(site_name="Kantor Pusat"), headers=admin).status_code == 201

    body = client.get(URL, headers=admin, params={"contract_status": "perpanjangan"}).json()
    assert body["kpis"]["expiring_contract_count"] == 1
    assert [row["site_name"] for row in body["items"]] == ["Pabrik Bekasi"]


def test_patch_updates_site_pic_and_contract_end_date(client, seed):
    admin = auth_headers(client)
    created = client.post(URL, json=_payload(), headers=admin).json()
    employee = client.post(
        f"/api/v1/employees?organization_id={seed['org'].id}",
        headers=admin,
        json={"employee_number": "PIC-001", "full_name": "Budi PIC"},
    )
    assert employee.status_code == 201, employee.text

    new_end = (_today() + timedelta(days=20)).isoformat()
    patched = client.patch(
        f"{URL}/{created['id']}",
        json={
            "region": "Jakarta Selatan",
            "pic_employee_id": employee.json()["id"],
            "contract_end_date": new_end,
        },
        headers=admin,
    )
    assert patched.status_code == 200, patched.text
    row = patched.json()
    assert row["region"] == "Jakarta Selatan"
    assert row["pic_name"] == "Budi PIC"
    assert row["contract_end_date"] == new_end
    assert row["contract_status"] == "perpanjangan"


def test_patch_rejects_unknown_pic(client, seed):
    admin = auth_headers(client)
    created = client.post(URL, json=_payload(), headers=admin).json()
    response = client.patch(
        f"{URL}/{created['id']}",
        json={"pic_employee_id": "00000000-0000-0000-0000-000000000001"},
        headers=admin,
    )
    assert response.status_code == 404, response.text


def test_site_can_hold_multiple_service_lines(client, seed):
    admin = auth_headers(client)
    today = _today()
    created = client.post(
        URL,
        json=_payload(service_lines=["security", "cleaning", "manpower"]),
        headers=admin,
    )
    assert created.status_code == 201, created.text
    assert set(created.json()["service_lines"]) == {"security", "cleaning", "manpower"}

    listing = client.get(URL, headers=admin).json()
    row = next(item for item in listing["items"] if item["id"] == created.json()["id"])
    assert set(row["service_lines"]) == {"security", "cleaning", "manpower"}

    updated = client.patch(
        f"{URL}/{row['id']}",
        json={"service_lines": ["security", "cleaning"]},
        headers=admin,
    )
    assert updated.status_code == 200, updated.text
    assert set(updated.json()["service_lines"]) == {"security", "cleaning"}


def test_site_without_client_has_no_contract_and_contract_can_be_added(client, seed):
    admin = auth_headers(client)
    today = _today()
    created = client.post(
        URL,
        json=_payload(client_name=None, service_line=None, contract_start_date=None, contract_end_date=None),
        headers=admin,
    )
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["contract_status"] == "tanpa_kontrak"
    assert row["client_name"] is None

    added = client.patch(
        f"{URL}/{row['id']}",
        json={
            "client_name": "PT Kontrak Baru",
            "service_line": "cleaning",
            "contract_reference": "CNT-1",
            "contract_start_date": today.isoformat(),
            "contract_end_date": (today + timedelta(days=365)).isoformat(),
            "contract_active": True,
        },
        headers=admin,
    )
    assert added.status_code == 200, added.text
    assert added.json()["contract_status"] == "aktif"
    assert added.json()["client_name"] == "PT Kontrak Baru"
    assert added.json()["contract_reference"] == "CNT-1"

    deactivated = client.patch(
        f"{URL}/{row['id']}",
        json={"contract_active": False},
        headers=admin,
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["contract_status"] == "tanpa_kontrak"


def test_contract_end_before_start_is_rejected(client, seed):
    admin = auth_headers(client)
    today = _today()
    response = client.post(
        URL,
        json=_payload(contract_end_date=(today - timedelta(days=1)).isoformat()),
        headers=admin,
    )
    assert response.status_code == 422, response.text


def test_employee_cannot_read_or_create_site_clients(client, seed, employee):
    assert client.get(URL, headers=employee["headers"]).status_code == 403
    assert client.post(URL, json=_payload(), headers=employee["headers"]).status_code == 403


def test_create_and_patch_accept_merged_office_fields(client, seed):
    admin = auth_headers(client)
    created = client.post(
        URL,
        json=_payload(
            code="jkt-sud",
            geofence_override_enabled=True,
            timezone="Asia/Makassar",
            weekly_scheduled_minutes_limit=2400,
            status="inactive",
        ),
        headers=admin,
    )
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["code"] == "JKT-SUD"
    assert row["geofence_override_enabled"] is True
    assert row["timezone"] == "Asia/Makassar"
    assert row["weekly_scheduled_minutes_limit"] == 2400
    assert row["status"] == "inactive"
    assert row["contract_status"] == "aktif"

    duplicate = client.post(URL, json=_payload(site_name="Gedung Lain", code="jkt-sud"), headers=admin)
    assert duplicate.status_code == 409, duplicate.text

    patched = client.patch(
        f"{URL}/{row['id']}",
        json={
            "code": "jkt-bar",
            "geofence_override_enabled": False,
            "timezone": "Asia/Jayapura",
            "weekly_scheduled_minutes_limit": 1800,
            "status": "active",
        },
        headers=admin,
    )
    assert patched.status_code == 200, patched.text
    updated = patched.json()
    assert updated["code"] == "JKT-BAR"
    assert updated["geofence_override_enabled"] is False
    assert updated["timezone"] == "Asia/Jayapura"
    assert updated["weekly_scheduled_minutes_limit"] == 1800
    assert updated["status"] == "active"
    assert updated["contract_status"] == "aktif"
    assert updated["client_name"] == "PT Maju Bersama"


def test_add_driver_with_office_form_preserves_other_contracts(client, seed):
    admin = auth_headers(client)
    created = client.post(
        URL, headers=admin,
        json=_payload(service_lines=["security", "cleaning"], contract_reference="REF-81"),
    )
    assert created.status_code == 201, created.text
    row = created.json()
    path = f"{URL}/{row['id']}"

    def save(lines, active=True):
        response = client.patch(path, headers=admin, json={
            "client_name": row["client_name"],
            "service_line": lines[0],
            "service_lines": lines,
            "contract_reference": "REF-81",
            "contract_start_date": row["contract_start_date"],
            "contract_end_date": row["contract_end_date"],
            "contract_active": active,
        })
        assert response.status_code == 200, response.text
        assert response.json()["service_lines"] == (sorted(lines) if active else [])

    save(["driver", "security", "cleaning"])
    save(["cleaning", "security", "driver"])
    save(["security", "cleaning"])
    save(["security", "cleaning", "driver"])
    save(["security", "cleaning", "driver"], active=False)


def test_future_contract_uses_inclusive_site_dates(client, seed, monkeypatch):
    from app.site_clients import service

    admin = auth_headers(client)
    start = _today() + timedelta(days=30)
    end = start + timedelta(days=60)
    created = client.post(URL, headers=admin, json=_payload(
        timezone="Asia/Jayapura", contract_start_date=start.isoformat(), contract_end_date=end.isoformat(),
    ))
    assert created.status_code == 201
    assert created.json()["contract_status"] == "tanpa_kontrak"
    assert created.json()["client_count"] == 0
    assert not created.json()["service_lines"]
    for day, expected in (
        (start - timedelta(days=1), "tanpa_kontrak"),
        (start, "aktif"),
        (end, "perpanjangan"),
        (end + timedelta(days=1), "tanpa_kontrak"),
    ):
        def local_day(zone):
            assert zone == "Asia/Jayapura"
            return day

        monkeypatch.setattr(service, "_local_today", local_day)
        listing = client.get(URL, headers=admin).json()
        active = expected != "tanpa_kontrak"
        assert listing["items"][0]["contract_status"] == expected
        assert listing["items"][0]["contract_active"] is active
        assert listing["kpis"]["active_client_count"] == int(active)
