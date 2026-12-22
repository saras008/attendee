from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.rate_limit import enforce_rate_limit
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas import ImportResult
from app.schemas.errors import RATE_LIMITED_RESPONSES
from app.services import employee_import_service

router = APIRouter(prefix="/employees/import", tags=["Employee Import"])
settings = get_settings()


async def _read_csv(file: UploadFile) -> bytes:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise ValidationError("Uploaded file must be a .csv file")
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise ValidationError("CSV file is too large")
    return content


async def _limit(ctx: TenantContext) -> None:
    await enforce_rate_limit(
        f"ratelimit:import:{ctx.user.id}",
        settings.import_rate_limit_max,
        settings.import_rate_limit_window_seconds,
        fail_closed=True,
    )


@router.get("/template")
async def template(ctx: TenantContext = Depends(get_tenant_context)):
    if not (ctx.is_super_admin or any(ctx.can_manage_organization(org_id) for org_id in ctx.organization_ids)):
        raise ForbiddenError("HR or super admin permission required")
    ctx.assert_read_only()
    content = employee_import_service.template_csv()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="employee_import_template.csv"'},
    )


@router.post("/validate", response_model=ImportResult, responses=RATE_LIMITED_RESPONSES)
async def validate_import(
    file: UploadFile,
    request: Request,
    organization_id: UUID = Query(...),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await _limit(ctx)
    content = await _read_csv(file)
    result = await employee_import_service.import_employees(
        db, ctx, organization_id, content, dry_run=True, atomic=True, request=request
    )
    await db.commit()
    return result


@router.post("", response_model=ImportResult, responses=RATE_LIMITED_RESPONSES)
async def import_employees(
    file: UploadFile,
    request: Request,
    organization_id: UUID = Query(...),
    dry_run: bool = Form(default=False),
    atomic: bool = Form(default=True),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await _limit(ctx)
    content = await _read_csv(file)
    try:
        result = await employee_import_service.import_employees(
            db, ctx, organization_id, content, dry_run=dry_run, atomic=atomic, request=request
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Employee data changed during import. Validate the CSV again.") from exc
    return result
