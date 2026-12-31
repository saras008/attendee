import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.services.biometric_administration import delete_template
from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.jobs.prune_biometric_templates import prune_expired_templates
from app.models.entities import BiometricProfile, BiometricTemplate, PrivacyCase, User, utcnow
from app.permissions.context import TenantContext
from tests.conftest import engine


def test_expired_held_template_cannot_verify_or_be_deleted(
    client, seed, enrolled_employee, monkeypatch
):
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)
    url = "/api/v1/biometrics/verification-sessions"
    headers = enrolled_employee["headers"]
    assert client.post(url, headers=headers).status_code == 201

    async def exercise(release=False):
        async with AsyncSession(engine, expire_on_commit=False) as db:
            template = (await db.scalars(select(BiometricTemplate))).one()
            now = utcnow()
            if not release:
                template.expires_at = now
                admin = await db.get(User, seed["admin"].id)
                db.add(
                    PrivacyCase(
                        organization_id=template.organization_id,
                        employee_id=template.employee_id,
                        creator=admin.id,
                        reference="HOLD-14",
                        kind="hold",
                        state="pending",
                        review_at=now + timedelta(days=1),
                    )
                )
                await db.flush()
                with pytest.raises(ConflictError, match="privacy"):
                    await delete_template(
                        db, TenantContext(user=admin, roles={"super_admin"}), template.employee_id
                    )
                result = await prune_expired_templates(db, now=now + timedelta(days=91))
                assert result["deleted"] == result["scores_cleared"] == 0
            else:
                order = (await db.scalars(select(PrivacyCase).where(PrivacyCase.kind == "hold"))).one()
                order.state = "released"
                await db.flush()
                result = await prune_expired_templates(db, now=now + timedelta(days=91))
                assert result["deleted"] == result["scores_cleared"] == 1
                assert await db.scalar(select(BiometricTemplate.id)) is None
                profile = (await db.scalars(select(BiometricProfile))).one()
                assert profile.active_template_id is None and profile.enrollment_status == "revoked"
            await db.commit()

    asyncio.run(exercise())
    assert client.post(url, headers=headers).status_code == 409
    asyncio.run(exercise(True))
