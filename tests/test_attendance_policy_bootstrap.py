import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendancePolicy
from tests.conftest import auth_headers, engine


def _policies(organization_id):
    async def load():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            return list((await db.scalars(
                select(AttendancePolicy).where(
                    AttendancePolicy.organization_id == organization_id
                )
            )).all())

    return asyncio.run(load())


def test_new_organization_gets_a_default_attendance_policy(client, seed):
    response = client.post(
        "/api/v1/organizations",
        headers=auth_headers(client),
        json={"name": "Klien Baru", "code": "BARU", "service_type": "cleaning"},
    )
    assert response.status_code == 201, response.text
    org_id = response.json()["id"]
    policies = _policies(org_id)
    assert len(policies) == 1
    assert policies[0].office_id is None
    assert policies[0].status == "active"
    assert policies[0].biometric_required is False
    assert policies[0].geofence_required is True


def test_office_and_employee_creation_do_not_duplicate_default_policy(client, seed):
    org_id = seed["org"].id
    office = client.post(
        f"/api/v1/offices?organization_id={org_id}",
        headers=auth_headers(client),
        json={"name": "Site Baru", "code": "SITE-BARU", "latitude": -6.2, "longitude": 106.8},
    )
    assert office.status_code == 201, office.text
    employee = client.post(
        f"/api/v1/employees?organization_id={org_id}",
        headers=auth_headers(client),
        json={
            "employee_number": "BOOTSTRAP-1",
            "full_name": "Pegawai Baru",
            "office_ids": [office.json()["id"]],
            "primary_office_id": office.json()["id"],
        },
    )
    assert employee.status_code == 201, employee.text
    policies = _policies(org_id)
    assert len(policies) == 1
