from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.device_sessions import access_user_query, mobile_access_user, valid_session
from app.core.security import decode_access_token
from app.models.entities import Role, User, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# The legacy app cannot attest its platform. Never grant a web session based on
# device_platform. Limit these password/device tokens to mobile operations.
def mobile_route(request):
    route = request.scope["route"].path.removeprefix(get_settings().api_v1_prefix)
    if route in {"/photo-policy", "/photo-reviews/mine", "/photo-archive", "/photo-archive/{artifact_id}"}:
        return request.method == "GET"
    if route in {"/photo-reviews", "/photo-privacy"}:
        return request.method == "POST"
    if route.endswith(("/export", "/download")):
        return False
    if request.method != "GET" and route.startswith(("/employees", "/offices", "/announcements")):
        return route.startswith("/announcements/{") and route.endswith(("/read", "/acknowledge"))
    return route in {
        "/auth/me", "/auth/permissions", "/auth/logout", "/config/mobile", "/config/flags", "/devices/me",
        "/driver/sos", "/driver/my-reviews", "/driver/monitor", "/driver/activity",
        "/driver/trips", "/driver/renewal", "/driver/organizations/{organization_id}/temporary-vehicles",
        "/employees", "/employees/me/shift/current", "/offices", "/shift-matrix/offices",
        "/admin/shifts/sites", "/admin/attendance-policies/notices", "/sync/presign",
    } or route.startswith((
        "/support/tickets", "/attendance/", "/biometrics/verification-sessions", "/shift-matrix/team/",
        "/roster/", "/cleaning/", "/guard/", "/announcements/", "/leave/",
        "/reports/overtime/", "/driver/dashboard", "/driver/activity/", "/driver/offline/",
        "/driver/trips/", "/driver/sos/", "/driver/corrections/", "/driver/orders/",
        "/employees/{", "/offices/{",
    ))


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

    audience = payload.get("aud")
    if audience == "mobile":
        user = await mobile_access_user(db, user_id, family_id, binding_id)
    else:
        user = await db.scalar(access_user_query(), {"auth_user_id": user_id})
    if not user or not user.is_active or user.token_version != token_version:
        raise credentials_error
    if audience != "mobile" and not await valid_session(db, user, audience, family_id, binding_id, request=request):
        raise credentials_error
    request.state.audit_identity = (user.id, user.organization_id, db.bind)
    if getattr(request.state, "monitor_only", False):
        route = request.scope["route"].path.removeprefix(get_settings().api_v1_prefix)
        if (request.method, route) not in {
            ("GET", "/auth/me"), ("GET", "/auth/permissions"), ("GET", "/auth/web/monitor"),
            ("POST", "/auth/web/step-up"), ("POST", "/auth/logout"),
        }:
            raise HTTPException(403, "monitor_only")
    mobile_only = (payload.get("aud") is None and family_id) or (
        get_settings().web_mfa_enabled and payload.get("aud") != "web"
    )
    if payload.get("aud") == "mobile" and request.scope["route"].path.removeprefix(
        get_settings().api_v1_prefix
    ).startswith(("/devices/", "/admin/devices", "/admin/device-requests/")):
        mobile_only = False
    if mobile_only and not mobile_route(request):
        raise HTTPException(403, "web_session_required")
    if payload.get("aud") == "mobile" or mobile_only:
        from app.services.mobile_config import enforce_mobile
        path = request.scope["route"].path.removeprefix(get_settings().api_v1_prefix)
        if path.startswith("/admin/mobile-config"):
            raise HTTPException(403, "web_session_required")
        await enforce_mobile(db, user, path)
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
            .where(UserRole.user_id == user.id,
                   (Role.name == "super_admin") | (UserRole.organization_id == user.organization_id))
        )
        roles = set(result.scalars().all())
        if not roles.intersection(allowed_roles):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker
