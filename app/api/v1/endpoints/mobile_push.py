from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import MobilePush, PersonalBinding
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.mobile_push import active_family, cipher, token_digest, unregister

router = APIRouter(prefix="/devices", tags=["Mobile Push"])


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr


async def owner(
    request: Request,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    audience, family, binding = request.state.session_scope
    if audience != "mobile" or not family or not binding:
        raise HTTPException(403, "mobile_binding_required")
    current = await db.scalar(
        select(PersonalBinding.id)
        .where(
            PersonalBinding.id == binding,
            PersonalBinding.organization_id == ctx.organization_id,
            PersonalBinding.user_id == ctx.user.id,
            PersonalBinding.state == "active",
            active_family(binding, family),
        )
        .with_for_update()
    )
    if not current:
        raise HTTPException(403, "mobile_binding_required")
    return binding, family


@router.post("/push", status_code=204)
async def register(
    payload: Registration,
    pair: Annotated[tuple[UUID, UUID], Depends(owner)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    import re

    binding, family = pair
    token = payload.token.get_secret_value()
    if not re.fullmatch(r"[A-Za-z0-9:_-]{32,4096}", token):
        raise HTTPException(422, "invalid_push_token")
    box = cipher(get_settings())
    if not box:
        raise HTTPException(503, "push_unavailable")
    digest = token_digest(token)
    await db.execute(delete(MobilePush).where(MobilePush.binding_id == binding))
    db.add(
        MobilePush(
            binding_id=binding,
            family_id=family,
            token_digest=digest,
            ciphertext=box.encrypt(token.encode()),
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        # Never remove a different account's registration on token collisions.
        await db.rollback()
        raise HTTPException(409, "push_registration_conflict") from None


@router.delete("/push", status_code=204)
async def remove(
    pair: Annotated[tuple[UUID, UUID], Depends(owner)], db: Annotated[AsyncSession, Depends(get_db)]
):
    await unregister(db, *pair)
    await db.commit()
