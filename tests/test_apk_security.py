"""Synthetic Android chains only. API fixtures require disposable PostGIS."""
import base64
import json
import os
import time
from datetime import datetime, timedelta, timezone

import pytest
from asn1crypto import core, parser
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.core.config import get_settings
from app.schemas.device_proofs import ApkEvidence
from app.services.android_attestation import OID, PACKAGE
from app.services.apk_security import evaluate, nonce_for
from tests.conftest import auth_headers, secondary_headers
from tests.test_device_proofs import installation, sign, LOGIN, EMPLOYEE_FIXTURE_EMAIL, ADMIN_PASSWORD


def seq(*members):
    return parser.emit(0, 1, 16, b"".join(members))


def group(value):
    return parser.emit(0, 1, 17, value)


def tag(number, value):
    return parser.emit(2, 1, number, value)


def num(number):
    return core.Integer(number).dump()


def blob(value):
    return core.OctetString(value).dump()


def enum(value):
    return parser.emit(0, 0, 10, bytes([value]))


def encoded(data):
    return base64.b64encode(data).decode()


def signed(key, data):
    return encoded(key.sign(data, ec.ECDSA(hashes.SHA256())))


def certificate(subject, issuer, key, ca_key, serial, extension=None):
    now = datetime.now(timezone.utc)
    builder = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
               .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer)]))
               .public_key(key.public_key()).serial_number(serial)
               .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
               .add_extension(x509.BasicConstraints(ca=extension is None, path_length=None), critical=True))
    if extension is not None:
        builder = builder.add_extension(x509.UnrecognizedExtension(OID, extension), critical=False)
    return builder.sign(ca_key, hashes.SHA256())


@pytest.fixture
def policy(tmp_path, monkeypatch):
    ca = ec.generate_private_key(ec.SECP256R1())
    root = certificate("Test root", "Test root", ca, ca, 100)
    anchors, status = tmp_path / "roots.pem", tmp_path / "status.json"
    anchors.write_bytes(root.public_bytes(serialization.Encoding.PEM))
    status.write_text('{"entries":{"ffff":{"status":"REVOKED"}}}')
    settings = get_settings()
    for name, value in dict(apk_signer_sha256="ab"*32, apk_artifact_sha256="cd"*32,
                            apk_revocations_file=str(status), apk_attestation_roots_file=str(anchors),
                            device_proofs_enabled=True, device_registration_enabled=True,
                            apk_security_mode="observe").items():
        monkeypatch.setattr(settings, name, value)

    def evidence(key, message, *, boot=0, level=1, challenge=None, signer="ab"*32, package=PACKAGE,
                 foreign=False, reported_package=PACKAGE, **kwargs):
        signals = json.dumps(dict({"package": reported_package, "version": 5, "signers": ["ab"*32], "apk": "cd"*32,
                             "root": False, "emulator": False, "debugger": False, "debuggable": False,
                             "splits": False}, **kwargs))
        nonce = nonce_for(message, key.public_key(), signals)
        identity = seq(group(seq(blob(package.encode()), num(5))), group(blob(bytes.fromhex(signer))))
        hardware = seq(tag(1, group(num(2))), tag(2, num(3)), tag(702, num(0)),
                       tag(704, seq(blob(b"test"), core.Boolean(True).dump(), enum(boot), blob(b"boot"))))
        extension = seq(num(3), enum(level), num(4), enum(level), blob(challenge or nonce), blob(b""),
                        seq(tag(709, blob(identity))), hardware)
        ephemeral = ec.generate_private_key(ec.SECP256R1())
        issuer = ec.generate_private_key(ec.SECP256R1()) if foreign else ca
        leaf = certificate("Test leaf", "Test root", ephemeral, issuer, 101, extension)
        return ApkEvidence(signals=signals, signal_signature=signed(key, nonce), key_signature=signed(ephemeral, nonce),
                           chain=[encoded(c.public_bytes(serialization.Encoding.DER)) for c in (leaf, root)])

    return settings, evidence, status


@pytest.mark.parametrize(("changes", "verdict", "reason"), [
    ({}, "low", None),
    ({"root": True}, "review", "root_indicators"),
    ({"emulator": True}, "review", "emulator_indicators"),
    ({"apk": "ef"*32}, "high", "artifact_mismatch"),
    ({"debugger": True}, "high", "debug_runtime"),
    ({"foreign": True}, "high", "invalid_attestation"),
    ({"level": 0}, "high", "software_attestation"),
    ({"boot": 2}, "high", "boot_unverified"),
    ({"package": "com.example.test"}, "high", "package_mismatch"),
    ({"signer": "01"*32}, "high", "attested_signer_mismatch"),
    ({"challenge": b"old"}, "high", "challenge_mismatch"),
])
def test_assessment(policy, changes, verdict, reason):
    settings, evidence, _ = policy
    key = ec.generate_private_key(ec.SECP256R1())
    proof = evidence(key, b"operation", **changes)
    result = evaluate(proof, b"operation", key.public_key(), settings)
    assert result.verdict == verdict, result
    if reason:
        assert reason in result.reasons


def test_revocation_staleness_and_bound_evidence(policy):
    settings, evidence, status = policy
    key = ec.generate_private_key(ec.SECP256R1())
    proof = evidence(key, b"login")
    assert evaluate(proof, b"refresh", key.public_key(), settings).verdict == "high"
    assert evaluate(proof, b"login", ec.generate_private_key(ec.SECP256R1()).public_key(), settings).verdict == "high"
    status.write_text('{"entries":{"65":{"status":"REVOKED"}}}')
    assert "revoked_certificate" in evaluate(proof, b"login", key.public_key(), settings).reasons
    old = time.time() - 100000
    os.utime(status, (old, old))
    assert "trust_data_unavailable" in evaluate(proof, b"login", key.public_key(), settings).reasons
    proof.signals += " "
    assert "invalid_signal_proof" in evaluate(proof, b"login", key.public_key(), settings).reasons


def test_apk_rollout_scope_and_replay(client, enrolled_employee, seed, policy, monkeypatch):
    settings, evidence, _ = policy
    outside = secondary_headers(client, seed, email="external@example.com", roles=["hr_admin"],
                                organization_id=seed["other"].id)
    admin = auth_headers(client)
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)

    def login(**extra):
        return client.post(LOGIN, json=dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD,
                                            installation={**device, **extra}))

    def answer(**changes):
        challenge = login().json()
        assert challenge["apk_evidence_requested"]
        proof = sign(key, challenge)
        proof["apk"] = evidence(key, base64.b64decode(challenge["signing_bytes"]), **changes).model_dump()
        return proof

    assert login(proof=answer(debuggable=True)).status_code == 200
    monkeypatch.setattr(settings, "apk_security_mode", "enforce")
    attempt = answer(apk="aa"*32)
    assert login(proof=attempt).status_code == 403
    assert login(proof=attempt).status_code == 409
    assert login(proof=sign(key, login().json())).status_code == 403
    assert login(proof=answer()).status_code == 200
    directory = "/api/v1/admin/devices?view=apk"
    assert client.get(directory, headers=outside).json()["items"] == []
    result = client.get(directory, headers=admin)
    assert result.status_code == 200
    assert not any(value in result.text for value in ("signal_signature", "chain", "cd"*32, "ab"*32))
    rows = result.json()["items"]
    assert len(rows) == 4 and sum(row["blocked"] for row in rows) == 2
    assert rows[0]["state"] == "low"
    after = directory + "&cursor=" + rows[0]["id"]
    assert client.get(after, headers=outside).status_code == 404
    assert client.get(after, headers=admin).json()["items"] == rows[1:]


def test_missing_or_invalid_attestation_never_gets_low_risk(policy):
    settings, evidence, status = policy
    key = ec.generate_private_key(ec.SECP256R1())
    proof = evidence(key, b"login")
    for broken in (
        {"key_signature": encoded(b"invalid")},
        {"chain": ["invalid"]},
        {"chain": list(reversed(proof.chain))},
    ):
        assert evaluate(proof.model_copy(update=broken), b"login", key.public_key(), settings).verdict == "high"
    assert evaluate(proof.model_copy(update={"chain": []}), b"login", key.public_key(), settings).verdict == "unknown"
    status.write_text('{"entries":{}}')
    assert evaluate(proof, b"login", key.public_key(), settings).verdict == "unknown"


def test_risk_retention(seed):
    import asyncio
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession
    from app.models.entities import ApkRiskEvent
    from app.services.apk_security import expire_events
    from tests.conftest import engine

    async def check():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            for days in (30, 29):
                db.add(ApkRiskEvent(organization_id=seed["org"].id, user_id=seed["admin"].id,
                                    operation="login", verdict="unknown", blocked=False,
                                    created_at=datetime.now(timezone.utc) - timedelta(days=days),
                                    reasons=["evidence_missing"]))
            await db.commit()
            await expire_events(db)
            remaining = list(await db.scalars(select(ApkRiskEvent)))
            assert len(remaining) == 1
            assert remaining[0].created_at > datetime.now(timezone.utc) - timedelta(days=30)
    asyncio.run(check())


def test_refresh_rechecks_policy_and_distinguishes_outage(client, enrolled_employee, policy, monkeypatch):
    settings, evidence, status = policy
    monkeypatch.setattr(settings, "apk_security_mode", "enforce")
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)

    def request(path, credentials, **changes):
        data = dict(credentials, installation=device)
        challenge = client.post(path, json=data).json()
        proof = sign(key, challenge)
        proof["apk"] = evidence(key, base64.b64decode(challenge["signing_bytes"]), **changes).model_dump()
        data["installation"] = dict(device, proof=proof)
        return client.post(path, json=data)

    tokens = request(LOGIN, dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD)).json()
    refresh = "/api/v1/auth/refresh"
    payload = {"refresh_token": tokens["refresh_token"]}
    assert request(refresh, payload, debugger=True).status_code == 403
    now = time.time()
    os.utime(status, (now - 90000, now - 90000))
    assert request(refresh, payload).status_code == 503
    os.utime(status, (now, now))
    assert request(refresh, payload).json()["refresh_token"] != payload["refresh_token"]


@pytest.mark.parametrize(("environment", "suffix"), [
    ("development", ".dev"), ("staging", ".staging"), ("production", ""),
])
def test_package_must_match_server_environment(policy, monkeypatch, environment, suffix):
    settings, evidence, _ = policy
    monkeypatch.setattr(settings, "app_env", environment)
    key = ec.generate_private_key(ec.SECP256R1())
    expected = PACKAGE + suffix
    other = PACKAGE if suffix else PACKAGE + ".staging"
    for claimed, attested in [(expected, expected), (expected, other), (other, expected)]:
        proof = evidence(key, b"login", reported_package=claimed, package=attested)
        result = evaluate(proof, b"login", key.public_key(), settings)
        if claimed == attested == expected:
            assert result.verdict == "low"
        else:
            assert "package_mismatch" in result.reasons
