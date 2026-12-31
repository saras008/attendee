"""Synthetic checks only. Never read or delete a stored photo."""
import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.photo_policy import PhotoPolicy
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.entities import AttendanceEvidenceArtifact
from app.permissions.context import TenantContext
from app.services import attendance_evidence_service as evidence
from app.services.media_retention import operational_photo_is_expired
from app.core.config import get_settings


def test_expired_photo_access_stops_before_storage(seed, monkeypatch):
    now = datetime.now(UTC)
    monkeypatch.setattr(evidence, "_now", lambda: now)

    async def unexpected_storage(*args):
        pytest.fail("No storage access for denied or expired evidence")
    monkeypatch.setattr(evidence, "get_target_for_profile_id", unexpected_storage)
    ctx = TenantContext(user=seed["admin"], roles={"hr_admin"})
    photo = AttendanceEvidenceArtifact(employee_id=uuid4(), organization_id=seed["org"].id,
                                       retention_expires_at=now)
    with pytest.raises(NotFoundError):
        asyncio.run(evidence.resolve_evidence_access(None, ctx, photo))
    photo.organization_id = seed["other"].id
    photo.retention_expires_at = now + timedelta(days=1)
    with pytest.raises(ForbiddenError):
        asyncio.run(evidence.resolve_evidence_access(None, ctx, photo))


def test_photo_caps_and_independent_category_cutoffs(monkeypatch):
    for invalid in ({"attendance_days": 91}, {"server_days": 91}, {"activity_days": 31}):
        with pytest.raises(ValidationError):
            PhotoPolicy(**invalid)
    now = datetime.now(UTC)
    settings = get_settings()
    monkeypatch.setattr(settings, "patrol_photo_retention_days", 7)
    monkeypatch.setattr(settings, "cleaning_photo_retention_days", 14)
    monkeypatch.setattr(settings, "issue_photo_retention_days", None)
    at = now - timedelta(days=7)
    assert operational_photo_is_expired("patrol", at, now=now)
    assert not operational_photo_is_expired("patrol", at + timedelta(seconds=1), now=now)
    assert not operational_photo_is_expired("cleaning", at, now=now)
    assert not operational_photo_is_expired("issue", at, now=now)
