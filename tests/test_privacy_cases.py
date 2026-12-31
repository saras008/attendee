import asyncio
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.privacy import web_access
from app.core.config import get_settings
from app.jobs.prune_audit_history import prune_old_audits
from app.models.entities import AttendanceEvidenceArtifact as Artifact
from app.models.entities import AuditLog, utcnow
from app.services import attendance_evidence_service as evidence
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_web_security import account, age_session, web_account  # noqa: F401

URL = "/api/v1/privacy/cases"


def test_register_and_preservation(client, seed, employee, monkeypatch, tmp_path):
    admin = auth_headers(client)
    assert client.get(URL, headers=admin).status_code == 403
    monkeypatch.setitem(client.app.dependency_overrides, web_access, lambda: None)
    assert client.get(URL, headers=admin).status_code == 403
    reviewer = secondary_headers(
        client, seed, email="review@primary.example.com", roles=["hr_admin"]
    )
    other = secondary_headers(
        client,
        seed,
        email="other@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    officers = {
        UUID(client.get("/api/v1/auth/permissions", headers=h).json()["user_id"])
        for h in (admin, reviewer, other, employee["headers"])
    }
    settings = get_settings()
    monkeypatch.setattr(settings, "privacy_officers", officers)
    monkeypatch.setattr(settings, "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "attendance_evidence_storage_backend", "local")
    assert client.get(URL, headers=employee["headers"]).status_code == 403
    base = {"employee_number": "EMP-ABSEN-01", "reference": "REF-001", "kind": "deletion"}
    assert client.post(URL, headers=other, json=base).status_code == 404
    deletion = client.post(URL, headers=admin, json=base).json()
    assert deletion["state"] == "open"
    assert client.post(URL, headers=admin, json=base).status_code == 409
    for kind in ("access", "correction", "incident", "consent"):
        row = client.post(
            URL, headers=admin, json={**base, "kind": kind, "reference": kind.upper()}
        ).json()
        action = "withdraw" if kind == "consent" else "close"
        assert (
            client.post(
                URL + "/" + row["id"], headers=admin, json={"action": action, "version": 1}
            ).status_code
            == 200
        )
    order = {**base, "kind": "hold", "reference": "ORDER-1"}
    assert client.post(URL, headers=admin, json=order).status_code == 422
    order["review_at"] = (utcnow() + timedelta(days=1)).isoformat()
    hold = client.post(URL, headers=admin, json=order).json()
    path = URL + "/" + hold["id"]
    approve = {"action": "confirm", "version": 1}
    assert client.get(URL, headers=other).json() == []
    assert client.post(path, headers=other, json=approve).status_code == 404
    assert client.post(path, headers=admin, json=approve).status_code == 403
    assert (
        client.post(URL, headers=admin, json={**base, "reference": "REF-002"}).json()["state"]
        == "review"
    )
    close = {"action": "close", "version": 2}
    request = URL + "/" + deletion["id"]
    assert client.post(request, headers=admin, json=close).status_code == 409
    local = "/api/v1/photo-privacy"
    data = {"event": "deletion_requested", "kind": "Absensi", "proof_id": "att-123456789-abc"}
    assert client.post(local, headers=employee["headers"], json=data).status_code == 200
    photo = client.get(local, headers=admin).json()[0]
    assert photo["review"]
    assert (
        client.post(
            local + "/" + photo["id"],
            headers=admin,
            json={"decision": "completed", "reason": "synthetic"},
        ).status_code
        == 409
    )

    original = tmp_path / "sample.jpg"
    preview = tmp_path / "sample.jpg.preview.jpg"

    async def cleanup(restore=False):
        async with AsyncSession(engine, expire_on_commit=False) as db:
            if restore:
                original.write_bytes(b"fixture")
                preview.write_bytes(b"fixture")
                old = utcnow() - timedelta(days=100)
                db.add(
                    Artifact(
                        organization_id=seed["org"].id,
                        employee_id=UUID(str(employee["employee_id"])),
                        artifact_type="clock_in_selfie",
                        storage_backend="local",
                        storage_key=original.name,
                        content_type="image/jpeg",
                        byte_size=7,
                        captured_at=old,
                        server_received_at=old,
                        retention_expires_at=old,
                    )
                )
                await db.flush()
            result = await evidence.prune_expired_evidence(db)
            await db.commit()
            if result["failed"]:
                assert await db.scalar(
                    select(AuditLog.id).where(AuditLog.action == "media.cleanup_failed")
                )
            return result

    pending = asyncio.run(cleanup(True))
    assert pending["scanned"] == 0 and pending["held"] == 1

    async def age_audit():
        async with AsyncSession(engine) as db:
            await prune_old_audits(
                db, now=utcnow() + timedelta(days=settings.audit_retention_days + 1)
            )
            await db.commit()

    asyncio.run(age_audit())
    assert client.get(local, headers=admin).json()[0]["id"] == photo["id"]
    assert client.post(path, headers=reviewer, json=approve).json()["state"] == "held"
    assert client.post(path, headers=reviewer, json=approve).status_code == 409
    assert asyncio.run(cleanup())["deleted"] == 0 and original.exists() and preview.exists()
    assert (
        client.post(path, headers=reviewer, json={"action": "release", "version": 2}).status_code
        == 200
    )
    assert client.post(request, headers=admin, json=close).status_code == 200
    assert original.exists()
    with monkeypatch.context() as patch:

        def fail(*args):
            raise OSError("synthetic")

        patch.setattr(evidence, "_delete_storage", fail)
        assert asyncio.run(cleanup())["failed"] == 1 and original.exists()
    assert asyncio.run(cleanup())["deleted"] == 1
    assert not original.exists() and not preview.exists()
    assert asyncio.run(cleanup(True))["deleted"] == 1
    assert not original.exists() and not preview.exists()
    assert asyncio.run(cleanup())["scanned"] == 0


def test_privacy_web_session(client, seed, account, monkeypatch):  # noqa: F811
    _, browser, issue = web_account(account)
    tokens = issue(browser)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    monkeypatch.setattr(get_settings(), "privacy_officers", {seed["admin"].id})
    assert client.get(URL, headers=headers).json() == []
    query = {"employee_number": "UNKNOWN", "reference": "CODE-1", "kind": "incident"}
    assert client.post(URL, headers=headers, json=query).status_code == 404
    age_session(tokens, mfa_at=utcnow() - timedelta(minutes=6))
    assert client.post(URL, headers=headers, json=query).status_code == 403


def test_shared_and_mismatched_storage(client, seed, employee, tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "attendance_evidence_storage_backend", "local")
    path = tmp_path / "shared.jpg"
    path.write_bytes(b"fixture")

    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            now = utcnow()
            for days, backend in [(-2, "local"), (2, "local"), (-1, "s3")]:
                db.add(
                    Artifact(
                        organization_id=seed["org"].id,
                        employee_id=UUID(str(employee["employee_id"])),
                        artifact_type="clock_in_selfie",
                        storage_backend=backend,
                        storage_key=path.name if backend == "local" else "missing.jpg",
                        content_type="image/jpeg",
                        byte_size=7,
                        captured_at=now,
                        server_received_at=now,
                        retention_expires_at=now + timedelta(days=days),
                    )
                )
            await db.flush()
            assert await evidence.prune_expired_evidence(db) == {
                "held": 0,
                "scanned": 2,
                "deleted": 1,
                "failed": 1,
                "shared": 1,
            }
            assert path.exists()
            assert len((await db.scalars(select(Artifact))).all()) == 2

    asyncio.run(scenario())
