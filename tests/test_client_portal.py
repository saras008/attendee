from datetime import datetime
from zoneinfo import ZoneInfo

from tests.conftest import auth_headers, secondary_headers


def _office(client, seed, code):
    response = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        json={"name": code, "code": code, "latitude": -6.2, "longitude": 106.8},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _client_account(client, seed, office, email):
    headers = secondary_headers(
        client,
        seed,
        email=email,
        roles=["client_viewer"],
        office_id=office["id"],
    )
    permissions = client.get("/api/v1/auth/permissions", headers=headers)
    assert permissions.status_code == 200, permissions.text
    return headers, permissions.json()["user_id"]


def test_client_portal_shows_only_active_contracted_services_and_offices(client, seed):
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    contracted_office = _office(client, seed, "CLIENT-SITE")
    second_office = _office(client, seed, "CLIENT-SITE-2")
    uncontracted_office = _office(client, seed, "OTHER-SITE")
    client_headers, client_user_id = _client_account(
        client, seed, contracted_office, "client@primary.example.com"
    )
    create_response = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=auth_headers(client),
        json={
            "name": "Customer Company",
            "code": "CUSTOMER",
            "user_ids": [client_user_id],
            "contracts": [
                {
                    "office_id": contracted_office["id"],
                    "service_line": "security",
                    "start_date": today,
                },
            ],
        },
    )
    assert create_response.status_code == 201, create_response.text

    response = client.get("/api/v1/client-portal/overview", headers=client_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert {service["code"] for service in data["services"]} == {"security"}
    assert {
        metric["service_line"] for metric in data["service_metrics"]
    } == {"security"}
    security_metrics = data["service_metrics"][0]
    assert security_metrics["patrol_scan_count_today"] == 0
    assert security_metrics["cleaning_open_issue_count"] == 0
    assert [site["office_id"] for site in data["sites"]] == [contracted_office["id"]]
    assert data["organization"]["name"] == "Customer Company"
    assert data["access"]["read_only"] is True

    two_service_contracts = [
        {
            "office_id": contracted_office["id"],
            "service_line": service_line,
            "start_date": today,
        }
        for service_line in ("security", "cleaning")
    ]
    configured = client.put(
        f"/api/v1/client-portal/admin/customers/{create_response.json()['id']}/configuration",
        headers=auth_headers(client),
        json={"user_ids": [client_user_id], "contracts": two_service_contracts},
    )
    assert configured.status_code == 200, configured.text
    response = client.get("/api/v1/client-portal/overview", headers=client_headers)
    two_service_data = response.json()
    assert {service["code"] for service in two_service_data["services"]} == {
        "security", "cleaning",
    }
    assert {
        metric["service_line"] for metric in two_service_data["service_metrics"]
    } == {"security", "cleaning"}

    all_service_contracts = [
        *two_service_contracts,
        {
            "office_id": second_office["id"],
            "service_line": "manpower",
            "start_date": today,
        },
    ]
    configured = client.put(
        f"/api/v1/client-portal/admin/customers/{create_response.json()['id']}/configuration",
        headers=auth_headers(client),
        json={"user_ids": [client_user_id], "contracts": all_service_contracts},
    )
    assert configured.status_code == 200, configured.text
    response = client.get("/api/v1/client-portal/overview", headers=client_headers)
    assert {service["code"] for service in response.json()["services"]} == {
        "security", "cleaning", "manpower",
    }
    assert {
        metric["service_line"] for metric in response.json()["service_metrics"]
    } == {"security", "cleaning", "manpower"}
    assert {site["office_id"] for site in response.json()["sites"]} == {
        contracted_office["id"], second_office["id"],
    }

    denied = client.get(
        f"/api/v1/client-portal/overview?office_id={uncontracted_office['id']}",
        headers=client_headers,
    )
    assert denied.status_code == 403


def test_client_viewer_cannot_manage_customer_contracts(client, seed):
    office = _office(client, seed, "CLIENT-MANAGE-SITE")
    client_headers, _ = _client_account(
        client, seed, office, "client-no-admin@primary.example.com"
    )
    response = client.get("/api/v1/client-portal/admin/customers", headers=client_headers)
    assert response.status_code == 403


def test_live_report_uses_profile_unless_attendance_is_linked_to_assignment(client, seed, employee):
    import asyncio
    from datetime import timedelta
    from uuid import UUID, uuid4

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.entities import AttendanceRecord, RosterAssignment, RosterPost
    from tests.conftest import engine

    headers = auth_headers(client)
    employee_id = UUID(employee["employee_id"])
    office_id = UUID(employee["office_id"])
    updated = client.patch(f"/api/v1/employees/{employee_id}", headers=headers, json={"service_line": "cleaning"})
    assert updated.status_code == 200, updated.text

    async def stage():
        now = datetime.now(ZoneInfo("Asia/Jakarta"))
        async with AsyncSession(engine) as db:
            post = RosterPost(organization_id=seed["org"].id, office_id=office_id, name="Pos Security", code="REPORT")
            record = AttendanceRecord(
                organization_id=seed["org"].id, office_id=office_id, employee_id=employee_id,
                attendance_type="check_in", status="accepted", occurred_at=now, actual_check_in=now,
                attendance_date=now.date(), idempotency_key=str(uuid4()),
            )
            db.add_all([post, record])
            await db.flush()
            assignment = RosterAssignment(
                organization_id=seed["org"].id, office_id=office_id, employee_id=employee_id, post_id=post.id,
                duty_date=now.date(), planned_start=now - timedelta(hours=1), planned_end=now + timedelta(hours=1),
                service_line="security",
            )
            db.add(assignment)
            await db.flush()
            ids = assignment.id, record.id
            await db.commit()
            return ids

    assignment_id, record_id = asyncio.run(stage())

    def overview():
        response = client.get("/api/v1/client-portal/overview", headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    data = overview()
    row = next(item for item in data["on_duty"] if item["employee_id"] == str(employee_id))
    assert (row["service_line"], row["service_line_source"], row["post_name"]) == ("cleaning", "employee", None)

    async def link():
        async with AsyncSession(engine) as db:
            assignment = await db.get(RosterAssignment, assignment_id)
            assignment.attendance_record_id = record_id
            assignment.status = "checked_in"
            await db.commit()

    asyncio.run(link())
    row = next(item for item in overview()["on_duty"] if item["employee_id"] == str(employee_id))
    assert (row["service_line"], row["service_line_source"], row["post_name"]) == ("security", "assignment", "Pos Security")


def test_client_totals_ignore_detail_cap_and_refresh_on_revocation(client, seed, employee):
    import asyncio
    from datetime import timedelta
    from uuid import UUID, uuid4

    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.entities import AttendanceRecord, ClientCompany, ClientServiceContract, UserRole
    from tests.conftest import engine

    org = seed["org"].id
    office = UUID(employee["office_id"])
    viewer, user = _client_account(client, seed, {"id": str(office)}, "aggregate@example.com")
    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    company = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=auth_headers(client),
        json={
            "name": "Aggregate",
            "code": "AGGREGATE",
            "user_ids": [user],
            "contracts": [
                {"office_id": str(office), "service_line": "security", "start_date": "2025-01-01"}
            ],
        },
    )
    assert company.status_code == 201, company.text

    async def stage():
        async with AsyncSession(engine) as db:
            for index in range(202):
                at = now - timedelta(days=index)
                db.add(AttendanceRecord(
                    organization_id=org,
                    office_id=office,
                    employee_id=UUID(employee["employee_id"]),
                    attendance_type="check_in",
                    status="accepted",
                    occurred_at=at,
                    actual_check_in=at,
                    attendance_date=at.date(),
                    service_line_at_entry="cleaning" if index == 0 else "security",
                    late_minutes=1 if index < 2 else 0,
                    idempotency_key=str(uuid4()),
                ))
            await db.commit()

    async def revoke():
        async with AsyncSession(engine) as db:
            await db.execute(delete(UserRole).where(UserRole.user_id == UUID(user)))
            await db.commit()

    asyncio.run(stage())
    url = "/api/v1/client-portal/overview"
    response = client.get(url, headers=viewer)
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    data = response.json()
    assert data["summary"]["on_duty_count"] == 201
    assert data["summary"]["late_count"] == 1
    assert data["service_metrics"][0]["on_duty_count"] == 201
    assert data["on_duty"] == data["roster"] == data["patrol_logs"] == []
    async def add_owner(line):
        async with AsyncSession(engine) as db:
            owner = ClientCompany(organization_id=org, name=line, code=line)
            db.add(owner)
            await db.flush()
            contract = ClientServiceContract(
                organization_id=org, client_company_id=owner.id, office_id=office,
                service_line=line, start_date=now.date() - timedelta(days=1), id=uuid4(),
            )
            contract_id = contract.id
            db.add(contract)
            await db.commit()
            return contract_id

    asyncio.run(add_owner("cleaning"))
    assert client.get(url, headers=viewer).status_code == 200
    conflict = asyncio.run(add_owner("security"))
    assert client.get(url, headers=viewer).status_code == 403

    async def clear_conflict():
        async with AsyncSession(engine) as db:
            await db.execute(delete(ClientServiceContract).where(ClientServiceContract.id == conflict))
            await db.commit()

    asyncio.run(clear_conflict())
    assert client.get(url, headers=viewer).status_code == 200
    asyncio.run(revoke())
    assert client.get(url, headers=viewer).status_code in (401, 403)
