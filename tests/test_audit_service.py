import asyncio
from uuid import uuid4

import pytest

from app.services.audit_service import log_audit


class Session:
    def add(self, value):
        self.value = value


def test_log_audit_accepts_system_context_with_actor_id():
    db = Session()
    actor_id = uuid4()
    entry = asyncio.run(
        log_audit(
            db,
            ctx=None,
            action="attendance.evidence_created",
            resource_type="attendance_evidence",
            organization_id=uuid4(),
            actor_id=actor_id,
            after={"artifact_type": "clock_in_selfie"},
        )
    )
    assert db.value is entry
    assert entry.actor_id == actor_id


def test_log_audit_requires_organization_without_context():
    with pytest.raises(ValueError, match="organization_id"):
        asyncio.run(
            log_audit(
                Session(),
                ctx=None,
                action="invalid",
                resource_type="test",
            )
        )


def test_redact_nested_credentials_and_private_content():
    from app.services.audit_service import redact
    result = redact({"safe": "kept", "items": [{"accessToken": "secret-text", "documentContent": "secret-text",
                     "recovery_codes": ["secret-text"], "old-password": "secret-text",
                     "faceEmbedding": "secret-text", "Authorization": "secret-text"}]})
    assert result["safe"] == "kept" and "secret-text" not in str(result)
