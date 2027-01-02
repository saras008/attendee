"""Run only through scripts/test-isolated.sh --rollback-drill. No schema downgrades."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient


def verify_mobile(client, headers, phase):
    result = client.get("/api/v1/attendance/summary", headers=headers)
    if result.status_code != 200:
        raise RuntimeError(f"{phase} mobile summary unavailable")
    summary = result.json()
    for name in ("total", "present", "late", "pending_review", "rejected", "approved",
                 "average_work_minutes", "total_overtime_minutes"):
        if type(summary.get(name)) is not int:
            raise RuntimeError(f"{phase} incompatible mobile summary field {name}")


def payload_digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def new_operation(office_id, profile):
    body = {
        "office_id": office_id,
        "latitude": -6.2,
        "longitude": 106.8,
        "gps_accuracy_meters": 12,
        "triggered_at": datetime.now(UTC).isoformat(),
        "idempotency_key": str(uuid4()),
    }
    if profile == "current":
        body.update(event_type="panic", note="Synthetic drill")
    return {"profile": profile, "body": body, "digest": payload_digest(body)}


def advance_queue(state, phase):
    if phase not in {"candidate", "previous", "restored candidate"}:
        raise ValueError("Unknown API phase")
    queued = state.get("queued")
    if phase == "candidate":
        if queued is not None:
            raise RuntimeError("Expected an empty initial queue")
        profiles = ["legacy", "current"]
    else:
        expected = "current" if phase == "previous" else "legacy"
        if (not queued or queued["profile"] != expected
                or queued["digest"] != payload_digest(queued["body"])
                or queued["body"]["office_id"] != state["office_id"]
                or "id" in queued):
            raise RuntimeError(f"{phase} lost or altered queued operation")
        state["events"].append(state.pop("queued"))
        profiles = ["legacy" if expected == "current" else "current"]
    for profile in profiles:
        state["events"].append(new_operation(state["office_id"], profile))
    if phase != "restored candidate":
        # The next API receives this persisted body for the very first time.
        state["queued"] = new_operation(
            state["office_id"], "current" if phase == "candidate" else "legacy"
        )
    return queued


def exercise(client, headers, state, phase):
    verify_mobile(client, headers, phase)
    issued = client.post("/api/v1/attendance/sessions", headers=headers, json={"event_type": "check_in"})
    if issued.status_code != 201 or issued.json()["office_id"] != state["office_id"]:
        raise RuntimeError(f"{phase} mobile check-in session HTTP {issued.status_code}")
    cancelled = client.delete("/api/v1/attendance/sessions/" + issued.json()["id"], headers=headers)
    if cancelled.status_code != 204:
        raise RuntimeError(f"{phase} mobile session cancellation HTTP {cancelled.status_code}")
    print(phase, "summary, check-in session and cancellation OK", flush=True)
    queued = advance_queue(state, phase)
    for event in state["events"]:
        if event["digest"] != payload_digest(event["body"]):
            raise RuntimeError("Persisted operation was modified")
        for _ in range(2):
            reply = client.post("/api/v1/guard/sos", headers=headers, json=event["body"])
            if reply.status_code != 201:
                raise RuntimeError(f"{phase} SOS HTTP {reply.status_code}")
            result = reply.json()
            if (
                result["duplicate"] != ("id" in event)
                or event.setdefault("id", result["id"]) != result["id"]
            ):
                raise RuntimeError(f"{phase} unstable receipt")
        if phase != "previous":
            changed = {**event["body"], "note": "Different request"}
            conflict = client.post("/api/v1/guard/sos", headers=headers, json=changed)
            if conflict.status_code != 409:
                raise RuntimeError("Changed request must conflict")
    if len({item["id"] for item in state["events"]}) != len(state["events"]):
        raise RuntimeError("Distinct operations shared a receipt")
    if queued:
        print(phase, "pending operation from prior API delivered once", flush=True)
    Path("events.json").write_text(json.dumps(state))
    print(phase, len(state["events"]), "unique receipts", flush=True)


def rollback():
    from app.main import app

    state = json.loads(Path("events.json").read_text())
    with TestClient(app) as client:
        request = json.load(sys.stdin)
        verify_mobile(client, request["headers"], "retained mobile session on previous API")
        print("existing mobile session accepted after rollback", flush=True)
        login = client.post("/api/v1/auth/login", json=request["login"])
        if login.status_code != 200:
            raise RuntimeError(f"Previous API login HTTP {login.status_code}")
        exercise(
            client, {"Authorization": "Bearer " + login.json()["access_token"]}, state, "previous"
        )


def drill():
    from tests import conftest as fixtures
    from tests.disposable import attest, check_target

    async def verify():
        marker = os.environ["FIXTURE_DB_MARKER"]
        check_target(fixtures.settings.app_env, fixtures.engine.url, marker)
        async with fixtures.engine.begin() as connection:
            await attest(connection, marker)

    asyncio.run(verify())
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "-m", "alembic", "current", "--check-heads"], check=True)
    seed = asyncio.run(fixtures.seed_test_identities())
    with TestClient(fixtures.app) as client:
        employee = fixtures.employee_context(client, seed)
        # Toggle only this test process. No external feature store, no real actors.
        settings = fixtures.settings
        settings.billing_enabled = False
        admin = fixtures.auth_headers(client)
        for state, expected in ((False, 403), (True, 200), (False, 403)):
            settings.client_portal_enabled = state
            if client.get("/api/v1/client-portal/overview", headers=admin).status_code != expected:
                raise RuntimeError("Independent portal activation failed")
            if client.get("/api/v1/billing/runs", headers=admin).status_code != 403:
                raise RuntimeError("Billing was activated implicitly")
        print("portal off/on/off, billing stayed closed", flush=True)
        exercise(
            client,
            employee["headers"],
            {"office_id": employee["office_id"], "events": []},
            "candidate",
        )
        previous = Path("previous")
        Path("events.json").replace(previous / "events.json")
        login = {"email": fixtures.EMPLOYEE_FIXTURE_EMAIL, "password": fixtures.ADMIN_PASSWORD}
        subprocess.run(
            [sys.executable, "rollback_drill.py", "--previous"],
            cwd=previous,
            input=json.dumps({"login": login, "headers": employee["headers"]}),
            text=True,
            check=True,
        )
        state = json.loads((previous / "events.json").read_text())
        exercise(client, employee["headers"], state, "restored candidate")


if __name__ == "__main__":
    if not os.environ.get("FIXTURE_DB_MARKER") or os.environ.get("APP_ENV") != "test":
        raise SystemExit("Use scripts/test-isolated.sh --rollback-drill")
    if sys.argv[1:] == ["--previous"]:
        rollback()
    else:
        drill()
