from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import jwt

from app.core.database import get_db
from app.core.device_sessions import valid_session
from app.core.security import decode_access_token
from app.models.entities import User, UserRole, Role

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        raw_user_id = payload.get("sub")
        if not raw_user_id:
            raise credentials_error
        user_id = UUID(str(raw_user_id))
        family_id = UUID(payload["sid"]) if "sid" in payload else None
        binding_id = UUID(payload["binding"]) if "binding" in payload else None
        token_version = int(payload.get("ver", 0))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_error

    user = await db.get(User, user_id)
    if not user or not user.is_active or user.token_version != token_version:
        raise credentials_error
    if not await valid_session(db, user, payload.get("aud"), family_id, binding_id):
        raise credentials_error
    request.state.session_scope = (payload.get("aud"), family_id, binding_id)
    return user


async def require_attendance_session(
    request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    audience, family_id, binding_id = request.state.session_scope
    if audience == "web":
        raise HTTPException(status_code=403, detail="Personal mobile session required")
    if audience == "mobile":
        # Serialize the sensitive write with suspension and replacement.
        await db.execute(select(User.id).where(User.id == user.id).with_for_update(read=True))
        if not await valid_session(db, user, audience, family_id, binding_id):
            raise HTTPException(status_code=401, detail="Inactive device session")


def require_roles(*allowed_roles: str):
    async def checker(
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        result = await db.execute(
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
        )
        roles = set(result.scalars().all())
        if not roles.intersection(allowed_roles):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker
