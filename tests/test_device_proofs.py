import base64
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.config import get_settings
from tests.biometric_fixtures import frames_for
from tests.conftest import ADMIN_PASSWORD, EMPLOYEE_FIXTURE_EMAIL

LOGIN = "/api/v1/auth/device-login"
REFRESH = "/api/v1/auth/refresh"


def installation(key):
    raw = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return dict(installation_id=str(uuid4()), public_key=base64.b64encode(raw).decode())


def sign(key, challenge):
    signature = key.sign(base64.b64decode(challenge["signing_bytes"]), ec.ECDSA(hashes.SHA256()))
    proof = dict(challenge_id=challenge["challenge_id"], signature=base64.b64encode(signature).decode())
    if face := challenge["registration"]:
        proof["capture"] = dict(session_token=face["session_token"], nonce=face["nonce"],
                                challenge_response=face["challenge_type"], frames=frames_for(face["challenge_type"]))
    return proof


def test_device_proofs(client, enrolled_employee, monkeypatch):
    monkeypatch.setattr(get_settings(), "web_mfa_enabled", True)
    settings = get_settings()
    key = ec.generate_private_key(ec.SECP256R1())
    other = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)
    credentials = dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD)

    def login(**extra):
        return client.post(LOGIN, json=dict(**credentials, installation={**device, **extra}))

    monkeypatch.setattr(settings, "device_proofs_enabled", True)
    monkeypatch.setattr(settings, "device_registration_enabled", False)
    assert login().status_code == 403
    monkeypatch.setattr(settings, "device_registration_enabled", True)
    challenge = login().json()
    assert "access_token" not in challenge
    assert login(proof=sign(other, challenge)).status_code == 403
    assert login(proof=sign(key, challenge)).status_code == 409
    challenge = login().json()
    failed = sign(key, challenge)
    failed["capture"]["frames"] = failed["capture"]["frames"][:1]
    assert login(proof=failed).status_code == 403
    assert login(proof=sign(key, challenge)).status_code == 409
    challenge = login().json()
    assert challenge["registration"]
    tokens = login(proof=sign(key, challenge)).json()
    raw = tokens["refresh_token"]
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 403
    assert login(public_key=installation(other)["public_key"]).status_code == 403
    monkeypatch.setattr(settings, "device_registration_enabled", False)
    challenge = login().json()
    assert challenge["registration"] is None
    proof = sign(key, challenge)
    second = login(proof=proof).json()["refresh_token"]
    assert login(proof=proof).status_code == 409

    def refresh(token, **extra):
        return client.post(REFRESH, json=dict(refresh_token=token, installation={**device, **extra}))

    proof = sign(key, refresh(raw).json())
    assert refresh(second, proof=proof).status_code == 409
    assert refresh(raw, proof=proof).json()["refresh_token"] != raw


def test_registration_requires_existing_template(client, employee, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "device_proofs_enabled", True)
    monkeypatch.setattr(settings, "device_registration_enabled", True)
    payload = dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD,
                   installation=installation(ec.generate_private_key(ec.SECP256R1())))
    assert client.post(LOGIN, json=payload).status_code == 409
    monkeypatch.setattr(settings, "app_env", "production")
    assert client.post(LOGIN, json=payload).status_code == 403


def test_terminated_employee_cannot_reuse_registered_device(client, enrolled_employee, monkeypatch):
    from tests.conftest import auth_headers

    admin = auth_headers(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "device_proofs_enabled", True)
    monkeypatch.setattr(settings, "device_registration_enabled", True)
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)

    def login(**extra):
        return client.post(LOGIN, json={
            "email": EMPLOYEE_FIXTURE_EMAIL, "password": ADMIN_PASSWORD,
            "installation": {**device, **extra},
        })

    tokens = login(proof=sign(key, login().json())).json()
    pending = sign(key, login().json())
    path = f"/api/v1/employees/{enrolled_employee['employee_id']}/status"
    assert client.patch(path, headers=admin, json={
        "status": "inactive", "employment_status": "terminated",
    }).status_code == 200
    assert login(proof=pending).status_code == 401
    assert client.post(REFRESH, json={
        "refresh_token": tokens["refresh_token"], "installation": device,
    }).status_code == 401
