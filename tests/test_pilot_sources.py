import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceEvent, AttendanceRecord
from app.services.pilot_feed import ClientWindow, publish_assembled
from app.services.pilot_metrics import Export
from app.services.pilot_sources import Aggregate, Observations, Participant, Verification, collect
from scripts.pilot_feed import from_database
from scripts.pilot_metrics import synthetic
from tests.conftest import engine
from tests.test_device_replacements import old  # noqa: F401


def test_database_feed(seed, employee, tmp_path):
    org = seed["org"].id
    person, site = UUID(employee["employee_id"]), UUID(employee["office_id"])
    now = datetime.now(UTC)
    start = now - timedelta(minutes=10)
    part = Participant(
        employee=person, site=site, build=10, namespace=UUID("30ea13fc-4609-4d61-885e-fee91ba65c40")
    )
    scope = {(site, 10)}
    sample = synthetic()
    c = sample["cohorts"][0]
    c.update(
        site=str(site),
        sessions=0,
        measured=0,
        crashed_sessions=0,
        submissions=[],
        receipts=[],
        reported={
            k: now.isoformat()
            for k in c["reported"]
            if k not in ("server", "client", "diagnostics")
        },
    )
    sample.update(organization=str(org), start=start.isoformat(), end=now.isoformat())
    server = Export.model_validate_json(json.dumps(sample))
    tx = "dcfd33b0-95ce-5baa-ad7d-f59c640c69cf"
    sample.update(
        source="attempt_history",
        cohorts=[
            {
                "site": str(site),
                "build": 10,
                "reported_at": now.isoformat(),
                "submissions": [
                    {
                        "transaction": tx,
                        "submitted": start.isoformat(),
                        "outcome": "technical",
                        "eligible_sync": start.isoformat(),
                    },
                    {
                        "transaction": tx,
                        "submitted": (start + timedelta(seconds=1)).isoformat(),
                        "outcome": "sent",
                    },
                ],
            }
        ],
    )
    client = ClientWindow.model_validate_json(json.dumps(sample))
    record, event = uuid4(), uuid4()
    parts = [
        Aggregate(
            partition=uuid4(),
            site=site,
            build=10,
            sessions=100,
            measured=100,
            crashed_sessions=i,
            reported_at=now - timedelta(seconds=i),
        )
        for i in range(2)
    ]
    inputs = Observations(
        organization=org,
        start=start,
        end=now,
        participants=[part],
        diagnostics=parts,
        checks={event: Verification(restored_record=record, evidence="verified")},
    )

    async def run():
        async with AsyncSession(engine) as db:
            db.add(
                AttendanceRecord(
                    id=record,
                    organization_id=org,
                    employee_id=person,
                    office_id=site,
                    occurred_at=start,
                    attendance_date=start.date(),
                    attendance_type="check_in",
                    idempotency_key="idem-signed",
                )
            )
            await db.flush()
            db.add(
                AttendanceEvent(
                    id=event,
                    organization_id=org,
                    employee_id=person,
                    attendance_record_id=record,
                    event_type="check_in",
                    event_timestamp=start,
                    server_received_at=start + timedelta(seconds=3),
                    idempotency_key="idem-signed",
                    geofence_status="inside",
                    metadata_json={"attendance_status": "present"},
                )
            )
            await db.flush()

            async def read(**changes):
                return await collect(
                    db, inputs.model_copy(update=changes), server, client, org, scope, now
                )

            merged = await read()
            row = merged.cohorts[0]
            assert str(row.receipts[0].transaction) == tx
            assert row.reported["diagnostics"] == parts[1].reported_at
            assert (row.sessions, row.measured, row.crashed_sessions) == (200, 200, 1)
            for changed in (True, False):
                result = publish_assembled(await read(), tmp_path, org, now)
                assert result["changed"] == changed and not result["metrics_hold"]
            raw = (tmp_path / f"{org}.json").read_text()
            for secret in (
                record,
                event,
                person,
                part.namespace,
                "idem-signed",
                parts[0].partition,
            ):
                assert str(secret) not in raw
            missing = await read(diagnostics=[])
            assert "diagnostics" not in missing.cohorts[0].reported
            for change in (
                {"organization": seed["other"].id},
                {"checks": {}},
                {"participants": [part, part]},
                {"participants": [part.model_copy(update={"employee": uuid4()})]},
                {"diagnostics": parts * 2},
                {"diagnostics": [parts[0].model_copy(update={"measured": 101})]},
            ):
                with pytest.raises(ValueError):
                    await read(**change)
            source = tmp_path / "sources"
            source.mkdir()
            for suffix, value in (("private", inputs), ("client", client), ("server", server)):
                (source / f"{org}.{suffix}.json").write_text(value.model_dump_json())
            await db.commit()
            assert not (await from_database(source, tmp_path, org, scope, now))["changed"]
            with pytest.raises(FileNotFoundError):
                await from_database(source, tmp_path, org, scope, now, per_participant=True)
            (source / f"{org}.{part.namespace}.client.json").write_text(client.model_dump_json())
            assert not (
                await from_database(source, tmp_path, org, scope, now, per_participant=True)
            )["changed"]
            with pytest.raises(ValueError, match="participant receipt"):
                await collect(
                    db, inputs, server, client, org, scope, now, owners={UUID(tx): uuid4()}
                )
            client.cohorts[0].submissions[0].outcome = "business"
            with pytest.raises(ValueError, match="business"):
                await read()
            client.cohorts[0].submissions = []
            assert publish_assembled((await read()), out, org, now)["metrics_hold"]

    out = tmp_path / "orphan"
    out.mkdir()
    asyncio.run(run())


def test_staging_window_to_dashboard(client, seed, enrolled_employee, old, monkeypatch, tmp_path):  # noqa: F811
    import hashlib

    from sqlalchemy import select

    from app.core.config import get_settings
    from app.models.entities import InstallationKey, PersonalBinding
    from tests.conftest import auth_headers

    org, namespace = seed["org"].id, uuid4()
    person, site = UUID(enrolled_employee["employee_id"]), UUID(enrolled_employee["office_id"])
    admin = auth_headers(client)
    mobile = old.headers()

    async def binding_info(build):
        async with AsyncSession(engine) as db:
            binding = (
                await db.scalars(
                    select(PersonalBinding).where(
                        PersonalBinding.organization_id == org,
                        PersonalBinding.employee_id == person,
                    )
                )
            ).one()
            key = await db.get(InstallationKey, binding.key_id)
            key.verified_build = build
            ident = binding.id
            await db.commit()
            return ident

    binding = asyncio.run(binding_info(None))
    now = datetime.now(UTC)
    start = now - timedelta(minutes=10)
    window = {"organization": str(org), "start": start.isoformat(), "end": now.isoformat()}
    cohort = {"site": str(site), "build": 7001}
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    output = tmp_path / "export"
    output.mkdir()
    member = dict(**cohort, employee=str(person), namespace=str(namespace), binding=str(binding))
    plan = dict(
        **window,
        participants=[member],
        checks={},
        diagnostics=[
            dict(
                **cohort,
                partition=str(uuid4()),
                measured=200,
                sessions=200,
                crashed_sessions=1,
                reported_at=now.isoformat(),
            )
        ],
    )
    config = private / f"{org}.private.json"
    config.write_text(json.dumps(plan))
    target = private / f"{org}.{namespace}.client.json"
    payload = json.dumps(
        dict(
            **window,
            source="attempt_history",
            cohorts=[
                dict(
                    **cohort,
                    reported_at=now.isoformat(),
                    submissions=[
                        {
                            "transaction": "dcfd33b0-95ce-5baa-ad7d-f59c640c69cf",
                            "outcome": "timeout",
                            "submitted": start.isoformat(),
                        }
                    ],
                )
            ],
        )
    ).encode()

    def send(actor=mobile, body=payload):
        return client.post(
            "/api/v1/devices/pilot-window",
            headers={
                **actor,
                "Content-Type": "application/octet-stream",
                "x-pilot-window": str(namespace),
            },
            content=body,
        )

    assert send().status_code == 404
    monkeypatch.setenv("MOBILE_PILOT_INBOX", str(private))
    monkeypatch.setenv("MOBILE_PILOT_EXPORT_DIR", str(output))
    assert send(admin).status_code == 403
    assert send().status_code == 403
    asyncio.run(binding_info(7001))
    monkeypatch.setenv("MOBILE_PILOT_EXPORT_DIR", str(private))
    assert send().status_code == 403
    monkeypatch.setenv("MOBILE_PILOT_EXPORT_DIR", str(output))
    config.write_text(json.dumps(plan | {"organization": str(seed["other"].id)}))
    assert send().status_code == 403
    for changes in (
        {"binding": None},
        {"employee": str(uuid4())},
        {"site": str(uuid4())},
        {"build": 1},
        {"binding": str(uuid4())},
    ):
        config.write_text(json.dumps(plan | {"participants": [member | changes]}))
        assert send().status_code == 403
    config.write_text(json.dumps(plan))
    assert send(body=b"{}").status_code == 409
    assert not target.exists()
    for _ in range(2):
        response = send()
        assert response.status_code == 200, response.text
        assert response.json() == {"receipt": hashlib.sha256(payload).hexdigest()}
    assert send(body=payload + b" ").status_code == 409
    assert target.read_bytes() == payload
    sample = synthetic()
    c = sample["cohorts"][0]
    c.update(
        **cohort,
        sessions=0,
        measured=0,
        crashed_sessions=0,
        submissions=[],
        receipts=[],
        reported={
            k: now.isoformat()
            for k in c["reported"]
            if k not in ("server", "client", "diagnostics")
        },
    )
    (private / f"{org}.server.json").write_text(json.dumps(sample | window))
    result = asyncio.run(
        from_database(private, output, org, {(site, 7001)}, now, per_participant=True)
    )
    assert result["changed"] and result["metrics_hold"]
    path = f"/api/v1/admin/mobile-config/health/{org}/devices"
    assert client.get(path, headers=mobile).status_code == 403
    health = client.get(path, headers=admin)
    assert health.json()["crash_free_percent"] == 99.5
    for secret in (binding, person, namespace):
        assert str(secret) not in health.text
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert send().status_code == 404
