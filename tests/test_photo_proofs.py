import asyncio
import base64
from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendancePolicy, AttendanceSession, Employee, EmployeeOffice, User
from app.services.attendance_evidence_service import render_watermarked_selfie
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_attendance_continuity import roster


def test_raster_watermark_and_rotation():
    buf = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (2400, 1200), "white").save(buf, "JPEG", exif=exif)
    result = render_watermarked_selfie(frame_b64=base64.b64encode(buf.getvalue()).decode(),
                                       organization_name="DEMO", watermark_lines=["TEST", "Lat 0 | Long 0"])
    with Image.open(BytesIO(result)) as photo:
        assert photo.size == (960, 1920)
        assert not photo.getexif()
        assert photo.getpixel((1, 1918))[0] < 200
        assert photo.getpixel((958, 1))[0] < 200
        assert photo.getpixel((450, 900))[0] > 240


def test_photo_settings_are_tenant_bound(client, seed, employee):
    endpoint = "/api/v1/photo-policy"
    assert client.get("/api/v1/photo-archive", headers=employee["headers"]).status_code == 403
    admin = auth_headers(client)
    response = client.get(endpoint, headers=employee["headers"])
    assert response.status_code == 200
    policy = response.json()["policy"]
    assert policy["attendance_days"] == 90
    assert client.patch(endpoint, headers=employee["headers"], json=policy).status_code == 403
    for change in ({"organization_id": str(seed["other"].id)}, {"activity_days": 31}, {"server_days": 0}):
        assert client.patch(endpoint, headers=admin, json={**policy, **change}).status_code == 422
    policy.update(share=False, attendance_days=14)
    assert client.patch(endpoint, headers=admin, json=policy).status_code == 200
    assert client.get(endpoint, headers=employee["headers"]).json()["policy"] == policy


def test_manual_request_needs_supervisor_then_hr(client, seed, employee):
    now = datetime.now(timezone.utc)
    asyncio.run(roster(seed, employee, now))
    email = "witness@primary.example.com"
    supervisor = secondary_headers(client, seed, email=email, roles=["supervisor"], office_id=employee["office_id"])
    hr = secondary_headers(client, seed, email="photohr@primary.example.com", roles=["hr_admin"])

    async def arrange():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            manager = await db.scalar(select(Employee).join(User, Employee.user_id == User.id).where(User.email == email))
            subject = await db.get(Employee, UUID(employee["employee_id"]))
            subject.manager_id = manager.id
            db.add(EmployeeOffice(employee_id=manager.id, office_id=UUID(employee["office_id"]),
                                  organization_id=subject.organization_id, is_primary=True))
            session = AttendanceSession(
                employee_id=subject.id, organization_id=subject.organization_id, office_id=UUID(employee["office_id"]),
                policy_id=await db.scalar(select(AttendancePolicy.id).where(AttendancePolicy.organization_id == subject.organization_id)),
                event_type="check_in", session_token_hash=str(uuid4()), biometric_verification_session_id=uuid4(),
                created_at=now - timedelta(minutes=1), expires_at=now + timedelta(minutes=1))
            db.add(session)
            await db.commit()
            return str(session.id)

    endpoint = "/api/v1/photo-reviews"
    data = dict(proof_id="att-123456789-abc", session_id=asyncio.run(arrange()),
                captured_at=now.isoformat(), reason="Server unavailable")
    assert client.post(endpoint, headers=supervisor, json=data).status_code == 404
    result = client.post(endpoint, headers=employee["headers"], json=data)
    assert result.status_code == 200, result.text
    assert client.post(endpoint, headers=employee["headers"], json=data).json() == result.json()
    assert client.get(endpoint, headers=supervisor).json()[0]["id"] == result.json()["id"]
    target = endpoint + "/" + result.json()["id"]
    decision = dict(approve=True, note="Witness checked attendance register", identity_verified=True)
    assert client.post(target, headers=hr, json=decision).status_code == 409
    assert client.post(target, headers=employee["headers"], json=decision).status_code == 403
    assert client.post(target, headers=supervisor, json=decision).json()["status"] == "hr"
    assert client.post(target, headers=supervisor, json=decision).status_code == 409
    assert client.post(target, headers=hr, json=decision).json()["status"] == "approved"
    assert client.get(endpoint + "/mine", headers=employee["headers"]).json()[0]["status"] == "approved"


def test_manual_signature_covers_shutter_time_session_and_image_digest():
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from app.api.v1.endpoints.photo_reviews import Investigation, valid_signature

    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    session_id = uuid4()
    digest = "a" * 64
    message = f"smart-attendance/v1/photo/{session_id}/att-123-abc/1767225600000/{digest}"
    signature = key.sign(message.encode(), ec.ECDSA(hashes.SHA256()))
    body = Investigation(session_id=session_id, proof_id="att-123-abc", captured_at="2026-01-01T00:00:00Z",
                         digest=digest, signature=base64.b64encode(signature).decode(), reason="Manual check")
    assert valid_signature(body, public)
    assert not valid_signature(body.model_copy(update={"digest": "b" * 64}), public)
    assert not valid_signature(body.model_copy(update={"session_id": uuid4()}), public)
    assert not valid_signature(body, None)


def test_local_deletion_request_is_owned_and_hr_only(client, seed, employee):
    endpoint = "/api/v1/photo-privacy"
    data = dict(event="deletion_requested", kind="Absensi", proof_id="att-123456789-abc")
    assert client.post(endpoint, headers=employee["headers"], json=data).status_code == 200
    assert client.get(endpoint, headers=employee["headers"]).status_code == 403
    hr = secondary_headers(client, seed, email="privacy@primary.example.com", roles=["hr_admin"])
    pending = client.get(endpoint, headers=hr).json()
    assert pending[0]["proof_id"] == data["proof_id"]
    path = endpoint + "/" + pending[0]["id"]
    decision = {"decision": "denied", "reason": "Review remains pending"}
    assert client.post(path, headers=employee["headers"], json=decision).status_code == 403
    assert client.post(path, headers=hr, json=decision).status_code == 200
    assert client.get(endpoint, headers=hr).json() == []
