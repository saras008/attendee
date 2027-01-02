import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CleaningPackageMember, ClientCompany, ClientServiceContract
from tests.conftest import ADMIN_PASSWORD, auth_headers, engine
from tests.test_cleaning_area_assignments_api import _employee, _office

BASE = "/api/v1/cleaning"


def setup_runs(client, seed):
    admin = auth_headers(client)
    site = _office(client, seed)
    now = datetime.now(UTC)
    start = now - timedelta(hours=3)
    end = start + timedelta(hours=8)
    window = {"planned_start": start.isoformat(), "planned_end": end.isoformat()}
    workers = []
    rosters = []
    for i in range(2):
        key = _employee(client, seed, site, f"CLN-{i}", f"Cleaning {i}")
        mail = f"cln-{i}@example.com"
        assert (
            client.post(
                f"/api/v1/employees/{key}/account",
                headers=admin,
                json={
                    "email": mail,
                    "password": ADMIN_PASSWORD,
                    "roles": [{"name": "employee"}],
                },
            ).status_code
            == 200
        )
        workers.append(auth_headers(client, mail))
        post = client.post(
            "/api/v1/roster/posts",
            headers=admin,
            json={
                "office_id": site,
                "name": f"Cleaning {i}",
                "code": f"C{i}",
                "service_line": "cleaning",
            },
        ).json()
        roster = client.post(
            "/api/v1/roster/assignments",
            headers=admin,
            json={
                "office_id": site,
                "post_id": post["id"],
                "employee_id": key,
                "service_line": "cleaning",
                "duty_date": start.date().isoformat(),
                **window,
            },
        )
        assert roster.status_code == 201, roster.text
        rosters.append(roster.json()["id"])
    area = client.post(
        BASE + "/areas",
        headers=admin,
        json={
            "office_id": site,
            "name": "Area A",
            "code": "AREA",
            "checklist_items": [{"code": "A", "label": "Floor"}, {"code": "B", "label": "Sink"}],
        },
    ).json()["id"]
    task = client.post(
        BASE + "/area-assignments",
        headers=admin,
        json={"cleaning_area_id": area, "roster_assignment_id": rosters[0], **window},
    ).json()["id"]

    async def prepare():
        async with AsyncSession(engine) as db:
            org = seed["org"].id
            company = ClientCompany(organization_id=org, name="Synth", code="SYNTH")
            db.add(company)
            await db.flush()
            db.add(
                ClientServiceContract(
                    organization_id=org,
                    client_company_id=company.id,
                    office_id=UUID(site),
                    service_line="cleaning",
                    start_date=start.date() - timedelta(days=1),
                )
            )
            db.add_all(
                [
                    CleaningPackageMember(assignment_id=UUID(task), roster_id=UUID(r))
                    for r in rosters
                ]
            )
            await db.commit()

    asyncio.run(prepare())
    return admin, site, workers, task, area, start.date()


def test_shared_runs_independent_and_retry_safe(client, seed):
    admin, _site, workers, key, _, day = setup_runs(client, seed)
    url = f"{BASE}/area-assignments/{key}/runs"
    body = {"series": str(uuid4()), "minutes": 240}
    assert client.post(url, headers=workers[0], json=body).status_code == 403
    for duplicate in (False, True):
        res = client.post(url, headers=admin, json=body)
        assert res.status_code == 200 and res.json()["duplicate"] == duplicate, res.text

    def read(worker):
        res = client.get(
            BASE + "/dashboard",
            headers=worker,
            params={"duty_date": day.isoformat(), "prefer_active": "true"},
        )
        assert res.status_code == 200, res.text
        return sorted(res.json()["assignments"], key=lambda item: item["area_planned_start"])

    a, b = read(workers[1])
    assert a["id"] == key and b["id"] != key and a["area_planned_end"] == b["area_planned_start"]
    assert len(a["members"]) == len(b["members"]) == 2
    for worker, code in zip(workers, ("A", "B"), strict=True):
        body = {
            "area_assignment_id": key,
            "completed_item_codes": [code],
            "idempotency_key": str(uuid4()),
        }
        for duplicate in (False, True):
            res = client.post(BASE + "/checklists", headers=worker, json=body)
            assert res.status_code == 201 and res.json()["duplicate"] == duplicate, res.text
    a, b = read(workers[0])
    assert a["checklist_complete"] and not b["checklist_complete"]


def test_critical_rework_preserves_first_decision(client, seed):
    admin, _, workers, key, _, _ = setup_runs(client, seed)
    url = f"{BASE}/area-assignments/{key}/rubric"
    rule = {"minimum": 80, "version": 0, "critical": ["B"], "weights": {"A": 99, "B": 1}}
    assert (
        client.put(url, headers=admin, json={**rule, "weights": {"A": 1, "B": 2}}).status_code
        == 422
    )
    assert client.put(url, headers=admin, json=rule).json()["version"] == 1
    assert client.put(url, headers=admin, json=rule).status_code == 409
    for failed in (["B"], []):
        task = client.post(
            BASE + "/checklists",
            headers=workers[0],
            json={
                "area_assignment_id": key,
                "completed_item_codes": ["A", "B"],
                "idempotency_key": str(uuid4()),
            },
        )
        assert task.status_code == 201, task.text
        body = {
            "area_assignment_id": key,
            "checklist_activity_id": task.json()["id"],
            "decision": "accepted",
            "failed_codes": failed,
            "rubric_version": 1,
            "score": 100,
            "idempotency_key": str(uuid4()),
        }
        res = client.post(BASE + "/inspections", headers=admin, json=body)
        assert res.status_code == 201, res.text
        inspection = res.json()["payload"]
        assert inspection["score"] == (99 if failed else 100)
        assert inspection["decision"] == ("rework" if failed else "accepted")
    items = client.get(f"{BASE}/area-assignments/{key}/activities", headers=admin).json()
    assert sorted(i["payload"]["score"] for i in items if i["activity_type"] == "inspection") == [
        99,
        100,
    ]


def test_supply_events_retry_threshold_and_equipment(client, seed):
    admin, site, workers, *_ = setup_runs(client, seed)
    url = f"{BASE}/supplies/{site}"
    assert client.get(url, headers=workers[0]).status_code == 403
    soap = client.post(
        url, headers=admin, json={"name": "Sabun", "unit": "ml", "stock": 10, "minimum": 3}
    ).json()["id"]
    body = {"supply_id": soap, "key": str(uuid4()), "action": "use", "quantity": 7}
    for duplicate in (False, True):
        res = client.post(url + "/events", headers=admin, json=body)
        assert res.json() == {"balance": 3, "duplicate": duplicate}, res.text
    for change in ({"quantity": 1}, {"key": str(uuid4())}):
        assert (
            client.post(url + "/events", headers=admin, json={**body, **change}).status_code == 409
        )
    data = client.get(url, headers=admin).json()
    assert data["items"][0]["low"] and len(data["events"]) == 1
    machine = client.post(
        url,
        headers=admin,
        json={"name": "Mesin", "unit": "unit", "stock": 1, "minimum": 0, "equipment": True},
    ).json()["id"]
    for action in ("damaged", "maintenance", "replaced"):
        assert (
            client.post(
                url + "/events",
                headers=admin,
                json={"supply_id": machine, "key": str(uuid4()), "action": action, "quantity": 0},
            ).status_code
            == 200
        )
    assert client.get(url, headers=admin).json()["items"][0]["condition"] == "ready"


def test_qr_reject_other_area_and_replay_after_rotation(client, seed):
    admin, site, workers, key, area, day = setup_runs(client, seed)
    other = client.post(
        BASE + "/areas",
        headers=admin,
        json={
            "office_id": site,
            "name": "Area B",
            "code": "SECOND",
            "checklist_items": [{"code": "C", "label": "Kaca"}],
        },
    ).json()["id"]

    def issue(id):
        result = client.put(BASE + f"/areas/{id}/qr", json={"enabled": True}, headers=admin)
        assert result.status_code == 200 and "no-store" in result.headers["cache-control"], (
            result.text
        )
        return result.json()["value"]

    token = issue(area)
    wrong = issue(other)
    employee = workers[0]
    dashboard = client.get(
        BASE + "/dashboard", params={"duty_date": day.isoformat()}, headers=employee
    )
    assert dashboard.json()["assignments"][0]["qr_digest"] and token not in dashboard.text
    body = {
        "area_assignment_id": key,
        "completed_item_codes": ["A", "B"],
        "idempotency_key": str(uuid4()),
    }
    for extra in ({}, {"area_qr": wrong}, {"damaged_qr": "Kode rusak tanpa foto"}):
        assert (
            client.post(BASE + "/checklists", headers=employee, json={**body, **extra}).status_code
            == 422
        )
    body["area_qr"] = token
    for duplicate in (False, True):
        res = client.post(BASE + "/checklists", headers=employee, json=body)
        assert (
            res.status_code == 201
            and res.json()["duplicate"] == duplicate
            and token not in res.text
        ), res.text
        issue(area)
    assert (
        client.post(
            BASE + "/checklists", headers=employee, json={**body, "idempotency_key": str(uuid4())}
        ).status_code
        == 422
    )
