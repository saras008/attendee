import asyncio
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.privacy import web_access
from app.biometrics.services import privacy
from app.core.config import get_settings
from app.jobs.prune_audit_history import prune_old_audits
from app.jobs.prune_biometric_templates import prune_expired_templates
from app.models.entities import BiometricAuditLog, BiometricTemplate, PrivacyCase, utcnow
from tests.biometric_fixtures import frames_for
from tests.conftest import auth_headers, engine

URL = "/api/v1/privacy/cases"
VERIFY = "/api/v1/biometrics/verification-sessions"


def officer(client, seed, monkeypatch):
    monkeypatch.setitem(client.app.dependency_overrides, web_access, lambda: None)
    monkeypatch.setattr(get_settings(), "privacy_officers", {seed["admin"].id})
    return auth_headers(client)


def test_general_consent_never_authorizes_face(client, seed, employee, monkeypatch):
    admin = officer(client, seed, monkeypatch)
    monkeypatch.setattr(get_settings(), "biometric_self_enrollment_enabled", True)
    path = "/api/v1/biometrics/me/enrollment-sessions"
    headers = employee["headers"]
    data = {"employee_number": "EMP-ABSEN-01", "reference": "SYNTH-001", "kind": "consent"}
    assert client.post(URL, headers=admin, json=data).status_code == 200
    assert client.post(path, headers=headers).json()["code"] == "face_consent_required"
    refused = client.post(
        URL, headers=admin, json={**data, "reference": "SYNTH-NO", "kind": "face_refusal"}
    )
    assert refused.json()["state"] == "denied"
    assert client.post(path, headers=headers).status_code == 409
    data.update(reference="SYNTH-002", kind="face_consent")
    assert client.post(URL, headers=admin, json=data).status_code == 422
    data.update(review_at=(utcnow() + timedelta(days=1)).isoformat())
    assert client.post(URL, headers=headers, json=data).status_code == 403
    assert client.post(URL, headers=admin, json=data).status_code == 200
    assert client.post(path, headers=headers).status_code == 201
    monkeypatch.setattr(privacy, "utcnow", lambda: utcnow() + timedelta(days=2))
    assert client.post(VERIFY, headers=headers).json()["code"] == "face_consent_required"


def test_withdraw_blocks_outstanding_session_and_hold_preserves_only(
    client, seed, enrolled_employee, monkeypatch
):
    headers = enrolled_employee["headers"]
    admin = officer(client, seed, monkeypatch)
    session = client.post(VERIFY, headers=headers).json()
    consent = next(
        row for row in client.get(URL, headers=admin).json() if row["kind"] == "face_consent"
    )
    hold = client.post(
        URL,
        headers=admin,
        json={
            "employee_number": "EMP-ABSEN-01",
            "reference": "SYNTH-HOLD",
            "kind": "hold",
            "review_at": (utcnow() + timedelta(days=1)).isoformat(),
        },
    ).json()
    response = client.post(
        URL + "/" + consent["id"], headers=admin, json={"action": "withdraw", "version": 1}
    )
    assert response.json()["state"] == "withdrawn"
    result = client.post(
        VERIFY + "/" + session["id"] + "/verify",
        headers=headers,
        json={
            "session_token": session["session_token"],
            "nonce": session["nonce"],
            "challenge_response": session["challenge_type"],
            "frames": frames_for(session["challenge_type"]),
        },
    )
    assert result.status_code == 409 and result.json()["code"] == "face_consent_required"
    monkeypatch.setattr(get_settings(), "biometric_enabled", False)

    async def cleanup():
        async with AsyncSession(engine) as db:
            template = (await db.scalars(select(BiometricTemplate))).one()
            assert template.template_status == "revoked"
            future = utcnow() + timedelta(days=91)
            assert (await prune_expired_templates(db))["deleted"] == 0
            await prune_old_audits(db, now=future)
            assert await db.scalar(select(BiometricAuditLog.id)) is not None
            order = await db.get(PrivacyCase, UUID(hold["id"]))
            order.state = "released"
            await db.flush()
            assert (await prune_expired_templates(db))["deleted"] == 1
            await prune_old_audits(db, now=future)
            assert await db.scalar(select(BiometricAuditLog.id)) is None
            await db.commit()

    asyncio.run(cleanup())


def test_cooldown_is_temporary_and_applies_to_already_issued_sessions(
    client, enrolled_employee, monkeypatch
):
    headers = enrolled_employee["headers"]
    sessions = [client.post(VERIFY, headers=headers).json() for _ in range(4)]

    def reject(session):
        return client.post(
            VERIFY + "/" + session["id"] + "/verify",
            headers=headers,
            json={
                "session_token": session["session_token"],
                "nonce": session["nonce"],
                "challenge_response": "wrong",
                "frames": frames_for(session["challenge_type"]),
            },
        )

    for session in sessions[:3]:
        assert reject(session).json()["verification_status"] == "rejected"
    assert reject(sessions[-1]).status_code == 429
    blocked = client.post(VERIFY, headers=headers)
    assert blocked.status_code == 429 and 0 < int(blocked.headers["Retry-After"]) <= 60
    assert blocked.json()["code"] == "face_cooldown"
    assert client.get("/api/v1/auth/permissions", headers=headers).status_code == 200
    monkeypatch.setattr(privacy, "utcnow", lambda: utcnow() + timedelta(seconds=61))
    assert client.post(VERIFY, headers=headers).status_code == 201
