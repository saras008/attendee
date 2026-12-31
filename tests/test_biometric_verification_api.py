import asyncio

from tests.biometric_fixtures import frames_for
from tests.conftest import auth_headers, record_face_consent


def _create_session(client, headers):
    return client.post("/api/v1/biometrics/verification-sessions", headers=headers)


def test_enrolled_employee_completes_verification_session(client, seed, enrolled_employee):
    headers = enrolled_employee["headers"]
    created = _create_session(client, headers)
    assert created.status_code == 201, created.text
    session = created.json()
    assert session["challenge"] == session["challenge_type"]
    assert session["instruction"]

    response = client.post(
        f"/api/v1/biometrics/verification-sessions/{session['id']}/verify",
        json={
            "session_token": session["session_token"],
            "nonce": session["nonce"],
            "challenge_response": session["challenge_type"],
            "frames": frames_for(session["challenge_type"]),
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["verification_status"] in {"verified", "review_required", "rejected"}


def test_verification_rejects_wrong_nonce(client, seed, enrolled_employee):
    headers = enrolled_employee["headers"]
    session = _create_session(client, headers).json()
    response = client.post(
        f"/api/v1/biometrics/verification-sessions/{session['id']}/verify",
        json={
            "session_token": session["session_token"],
            "nonce": "x" * 24,
            "challenge_response": session["challenge_type"],
            "frames": frames_for(session["challenge_type"]),
        },
        headers=headers,
    )
    assert response.status_code in (409, 422), response.text


def test_verification_session_requires_authentication(client, seed):
    response = client.post(f"/api/v1/biometrics/verification-sessions")
    assert response.status_code == 401


def test_verification_session_requires_active_template(client, seed, employee):
    response = _create_session(client, employee["headers"])
    assert response.status_code == 409, response.text


def _enable_self_enrollment(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "biometric_self_enrollment_enabled", True)


def test_self_enrollment_is_disabled_by_default(client, seed, employee):
    headers = employee["headers"]
    status = client.get("/api/v1/biometrics/me/status", headers=headers)
    assert status.status_code == 200, status.text
    assert status.json() == {
        "biometric_enabled": False,
        "enrollment_enabled": False,
        "enrollment_status": "not_enrolled",
        "has_active_template": False,
    }
    created = client.post("/api/v1/biometrics/me/enrollment-sessions", headers=headers)
    assert created.status_code == 403, created.text


def test_self_enrollment_is_not_advertised_while_biometrics_are_disabled(client, seed, employee, monkeypatch):
    _enable_self_enrollment(monkeypatch)
    status = client.get("/api/v1/biometrics/me/status", headers=employee["headers"])
    assert status.status_code == 200, status.text
    assert status.json()["biometric_enabled"] is False
    assert status.json()["enrollment_enabled"] is False


def test_self_enrollment_waits_for_hr_approval(client, seed, employee, monkeypatch):
    _enable_self_enrollment(monkeypatch)
    asyncio.run(record_face_consent(seed, employee["employee_id"]))
    headers = employee["headers"]
    created = client.post("/api/v1/biometrics/me/enrollment-sessions", headers=headers)
    assert created.status_code == 201, created.text
    session = created.json()

    captured = client.post(
        f"/api/v1/biometrics/me/enrollment-sessions/{session['id']}/capture",
        json={
            "session_token": session["session_token"],
            "nonce": session["nonce"],
            "challenge_response": session["challenge_type"],
            "frames": frames_for(session["challenge_type"]),
        },
        headers=headers,
    )
    assert captured.status_code == 200, captured.text
    assert captured.json()["passed"] is True

    submitted = client.post(
        f"/api/v1/biometrics/me/enrollment-sessions/{session['id']}/submit",
        json={"session_token": session["session_token"]},
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["approval_required"] is True

    pending = client.get("/api/v1/biometrics/me/status", headers=headers).json()
    assert pending["enrollment_status"] == "pending_approval"
    assert pending["has_active_template"] is False

    approved = client.post(
        f"/api/v1/biometrics/enrollment-sessions/{session['id']}/approve",
        headers=auth_headers(client),
    )
    assert approved.status_code == 200, approved.text
    final = client.get("/api/v1/biometrics/me/status", headers=headers).json()
    assert final["enrollment_status"] == "enrolled"
    assert final["has_active_template"] is True


def test_employee_cannot_approve_own_enrollment(client, seed, employee, monkeypatch):
    _enable_self_enrollment(monkeypatch)
    asyncio.run(record_face_consent(seed, employee["employee_id"]))
    headers = employee["headers"]
    session = client.post("/api/v1/biometrics/me/enrollment-sessions", headers=headers).json()
    response = client.post(
        f"/api/v1/biometrics/enrollment-sessions/{session['id']}/approve", headers=headers,
    )
    assert response.status_code == 403, response.text
