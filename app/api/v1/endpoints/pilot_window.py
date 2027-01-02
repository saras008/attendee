"""Private device-to-worker handoff, only mounted in staging and tests."""

import asyncio
import io
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Employee, EmployeeOffice, InstallationKey, Office, PersonalBinding
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.mobile_push import active_family
from app.services.pilot_feed import MAX_BYTES, read_feed
from app.services.pilot_receive import receive
from app.services.pilot_sources import Observations

router = APIRouter()


@router.post("/devices/pilot-window", include_in_schema=False)
async def transfer(
    request: Request,
    response: Response,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    settings = get_settings()
    root = os.getenv("MOBILE_PILOT_INBOX")
    if (
        settings.app_env not in {"staging", "test"}
        or not settings.device_proofs_enabled
        or not root
        or not Path(root).is_absolute()
    ):
        raise HTTPException(404, "pilot_unavailable")
    audience, family, binding = request.state.session_scope
    if audience != "mobile" or not family or not binding or not ctx.employee_id:
        raise HTTPException(403, "pilot_scope_required")
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "pilot_bytes_required")
    org = ctx.organization_id
    folder = Path(root)
    try:
        namespace = UUID(request.headers.get("x-pilot-window", ""))
        public = os.getenv("MOBILE_PILOT_EXPORT_DIR")
        if public and (
            folder.resolve().is_relative_to(Path(public).resolve())
            or Path(public).resolve().is_relative_to(folder.resolve())
        ):
            raise ValueError
        if folder.is_symlink() or folder.stat().st_mode & 0o077:
            raise ValueError
        plan = await asyncio.to_thread(read_feed, folder / f"{org}.private.json", Observations)
        members = [p for p in plan.participants if p.namespace == namespace]
        if (
            plan.organization != org
            or len(members) != 1
            or members[0].binding != binding
            or members[0].employee != ctx.employee_id
        ):
            raise ValueError
    except (ValueError, OSError, RecursionError):
        raise HTTPException(403, "pilot_scope_required") from None

    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "pilot_too_large")
        payload.extend(chunk)

    # Recheck after upload, keeping the binding locked only during the local write.
    participant = members[0]
    current = await db.scalar(
        select(PersonalBinding.id)
        .join(InstallationKey, InstallationKey.id == PersonalBinding.key_id)
        .join(Employee, Employee.id == PersonalBinding.employee_id)
        .join(EmployeeOffice, EmployeeOffice.employee_id == PersonalBinding.employee_id)
        .join(Office, Office.id == EmployeeOffice.office_id)
        .where(
            PersonalBinding.id == binding,
            PersonalBinding.organization_id == org,
            PersonalBinding.user_id == ctx.user.id,
            PersonalBinding.employee_id == ctx.employee_id,
            PersonalBinding.state == "active",
            PersonalBinding.ended_at.is_(None),
            active_family(binding, family),
            InstallationKey.organization_id == org,
            InstallationKey.purpose == "personal",
            InstallationKey.verified_build == participant.build,
            Employee.organization_id == org,
            Employee.user_id == ctx.user.id,
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
            EmployeeOffice.organization_id == org,
            Office.status == "active",
            Office.organization_id == org,
            Office.id == participant.site,
            Office.deleted_at.is_(None),
        )
        .with_for_update(of=PersonalBinding)
    )
    if not current:
        raise HTTPException(403, "pilot_scope_required")
    try:
        receipt = await asyncio.to_thread(
            receive,
            folder,
            org,
            namespace,
            io.BytesIO(payload),
            datetime.now(UTC),
            authorized=participant,
        )
    except (ValueError, OSError, RecursionError):
        raise HTTPException(409, "pilot_window_not_accepted") from None
    response.headers["Cache-Control"] = "no-store"
    return {"receipt": receipt}
