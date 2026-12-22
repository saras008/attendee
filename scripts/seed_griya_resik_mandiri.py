"""Idempotent demo tenant seed for real-device testing.

Creates one organization (Griya Resik Mandiri), one office at the supplied
coordinates, 1 HR, 1 danru/supervisor, 5 security employees, accounts, today's
roster assignments, and an active non-biometric attendance policy.

Usage (secrets stay in the environment, never in this file):
    uv run python scripts/seed_griya_resik_mandiri.py
"""

import argparse
import os
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from app.core.config import get_settings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ORG_NAME = "Griya Resik Mandiri"
ORG_CODE = "GRM"
OFFICE_NAME = "Griya Resik Mandiri HQ"
OFFICE_CODE = "GRM-HQ"
LATITUDE = -6.5149427
LONGITUDE = 106.8060391
PASSWORD = os.getenv("SEED_TEST_PASSWORD", "Testing-Password-123!")

PEOPLE = [
    ("GRM-HR-001", "HR Griya Resik Mandiri", "hr.grm@griyaresikmandiri.co.id", "hr_admin"),
    ("GRM-SPV-001", "Danru Griya Resik Mandiri", "danru.grm@griyaresikmandiri.co.id", "supervisor"),
    *[
        (f"GRM-SEC-{index:03d}", f"Security Griya {index}", f"security{index}.grm@griyaresikmandiri.co.id", "employee")
        for index in range(1, 6)
    ],
]


def client_for(base_url: str) -> httpx.Client:
    headers = {"kiri-skip-warning": "1"}
    return httpx.Client(base_url=base_url, headers=headers, timeout=30)


def request(client: httpx.Client, method: str, path: str, token: str | None = None, **kwargs):
    headers = dict(kwargs.pop("headers", {}))
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = client.request(method, path, headers=headers, **kwargs)
    if response.status_code >= 400:
        if response.status_code == 409:
            return None
        raise RuntimeError(f"{method} {path} failed: {response.status_code} {response.text[:300]}")
    return response.json() if response.content else None


def find_or_create_org(client: httpx.Client, token: str) -> str:
    rows = request(client, "GET", "/organizations", token, params={"search": ORG_NAME, "page_size": 100})["items"]
    for row in rows:
        if row["name"] == ORG_NAME:
            return row["id"]
    return request(
        client,
        "POST",
        "/organizations",
        token,
        json={
            "name": ORG_NAME,
            "code": ORG_CODE,
            "service_type": "security",
            "timezone": "Asia/Jakarta",
            "address": f"Griya Resik Mandiri — {LATITUDE},{LONGITUDE}",
        },
    )["id"]


def find_or_create_office(client: httpx.Client, token: str, org_id: str) -> str:
    rows = request(
        client, "GET", "/offices", token,
        params={"organization_id": org_id, "page_size": 100},
    )["items"]
    for row in rows:
        if row["code"] == OFFICE_CODE:
            return row["id"]
    return request(
        client,
        "POST",
        "/offices",
        token,
        params={"organization_id": org_id},
        json={
            "name": OFFICE_NAME,
            "code": OFFICE_CODE,
            "address": "Griya Resik Mandiri, Jakarta (Google Maps -6.5149427,106.8060391)",
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "geofence_radius": 100,
            "timezone": "Asia/Jakarta",
        },
    )["id"]


def find_or_create_security_position(client: httpx.Client, token: str, org_id: str) -> str:
    rows = request(
        client, "GET", "/positions", token,
        params={"organization_id": org_id, "search": "Security Guard", "page_size": 100},
    )["items"]
    for row in rows:
        if row["code"] == "GRM-SECURITY":
            return row["id"]
    return request(
        client,
        "POST",
        "/positions",
        token,
        params={"organization_id": org_id},
        json={
            "name": "Security Guard",
            "code": "GRM-SECURITY",
            "description": "Keamanan Griya Resik Mandiri yang berhak ditugaskan patroli.",
        },
    )["id"]


def ensure_policy(org_id: str, office_id: str) -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()

    async def run():
        async with engine.begin() as db:
            existing = await db.scalar(
                text("SELECT id FROM attendance_policies WHERE organization_id = :org AND code = :code"),
                {"org": uuid.UUID(org_id), "code": "GRM-SECURITY-DEFAULT"},
            )
            if existing:
                return
            await db.execute(
                text("""
                    INSERT INTO attendance_policies (
                        id, organization_id, office_id, name, code,
                        geofence_required, biometric_required, liveness_required,
                        geofence_radius_meters, timezone,
                        effective_from, effective_until, status
                    ) VALUES (
                        :id, :org, :office, :name, :code,
                        true, false, false,
                        100, 'Asia/Jakarta',
                        :from_date, :until_date, 'active'
                    )
                """),
                {
                    "id": uuid.uuid4(),
                    "org": uuid.UUID(org_id),
                    "office": uuid.UUID(office_id),
                    "name": "Kebijakan Security Griya Resik Mandiri",
                    "code": "GRM-SECURITY-DEFAULT",
                    "from_date": today,
                    "until_date": today + timedelta(days=365),
                },
            )

    import asyncio
    asyncio.run(run())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-url",
        default=os.getenv("SEED_API_BASE_URL", "https://attendance-api-ytkb3r.runkiri.cloud/api/v1"),
    )
    args = parser.parse_args()

    settings = get_settings()
    admin_email = settings.bootstrap_admin_email
    admin_password = settings.bootstrap_admin_password
    database_url = os.getenv("SEED_DATABASE_URL") or settings.database_url
    database_url = database_url.replace("localhost:5432", "localhost:15432").replace(
        "127.0.0.1:5432", "127.0.0.1:15432"
    )
    os.environ["DATABASE_URL"] = database_url

    with client_for(args.base_url) as client:
        token = request(
            client, "POST", "/auth/login",
            json={"email": admin_email, "password": admin_password},
        )["access_token"]

        org_id = find_or_create_org(client, token)
        office_id = find_or_create_office(client, token, org_id)
        security_position_id = find_or_create_security_position(client, token, org_id)
        ensure_policy(org_id, office_id)

        employees = request(
            client, "GET", "/employees", token,
            params={"organization_id": org_id, "page_size": 100},
        )["items"]
        by_number = {row["employee_number"]: row for row in employees}
        supervisor_employee_id = by_number.get("GRM-SPV-001", {}).get("id")

        for number, name, email, role in PEOPLE:
            employee = by_number.get(number)
            if employee is None:
                employee = request(
                    client, "POST", "/employees", token,
                    params={"organization_id": org_id},
                    json={
                        "employee_number": number,
                        "full_name": name,
                        "email": email,
                        "employment_status": "active",
                        **({"position_id": security_position_id} if role == "employee" else {}),
                        **(
                            {"manager_id": supervisor_employee_id}
                            if role == "employee" and supervisor_employee_id
                            else {}
                        ),
                        "office_ids": [office_id],
                        "primary_office_id": office_id,
                    },
                )
            elif role == "employee" and (
                not employee.get("position_id")
                or employee.get("manager_id") != supervisor_employee_id
            ):
                employee = request(
                    client, "PATCH", f"/employees/{employee['id']}", token,
                    json={
                        "position_id": security_position_id,
                        "manager_id": supervisor_employee_id,
                    },
                )
            if role == "supervisor":
                supervisor_employee_id = employee["id"]
            grant = {"name": role, "organization_id": org_id}
            if role != "employee":
                grant["office_id"] = office_id
            request(
                client, "POST", f"/employees/{employee['id']}/account", token,
                json={"email": email, "password": PASSWORD, "full_name": name, "roles": [grant]},
            )

        posts = request(client, "GET", "/roster/posts", token, params={"office_id": office_id})
        posts_by_code = {p["code"]: p for p in posts}

        tz = ZoneInfo("Asia/Jakarta")
        duty = datetime.now(tz).date()
        start = datetime.combine(duty, time(7, 0), tzinfo=tz).isoformat()
        end = datetime.combine(duty, time(15, 0), tzinfo=tz).isoformat()
        assignments = request(
            client, "GET", "/roster/assignments", token,
            params={"office_id": office_id, "duty_date": duty.isoformat()},
        )
        assigned = {row["employee_id"] for row in assignments}
        employees = request(
            client, "GET", "/employees", token,
            params={"organization_id": org_id, "page_size": 100},
        )["items"]
        for employee in employees:
            number = employee["employee_number"]
            if number not in {p[0] for p in PEOPLE}:
                continue
            post_code = f"GRM-POS-{number.replace('GRM-', '')}"
            post = posts_by_code.get(post_code)
            if post is None:
                post = request(
                    client, "POST", "/roster/posts", token,
                    json={
                        "office_id": office_id,
                        "name": f"Pos {number}",
                        "code": post_code,
                        "service_line": "security",
                    },
                )
                posts_by_code[post_code] = post
            if employee["id"] in assigned:
                continue
            request(
                client, "POST", "/roster/assignments", token,
                json={
                    "office_id": office_id,
                    "post_id": post["id"],
                    "employee_id": employee["id"],
                    "service_line": "security",
                    "duty_date": duty.isoformat(),
                    "planned_start": start,
                    "planned_end": end,
                },
            )

    print(f"Seed complete: org={org_id} office={office_id} users={len(PEOPLE)} duty_date={duty}")
    print("Test credentials:")
    for _number, _name, email, role in PEOPLE:
        print(f"  {role:10s} {email}")


if __name__ == "__main__":
    main()
