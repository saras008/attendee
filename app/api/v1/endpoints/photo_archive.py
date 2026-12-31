"""Owner-only recovery on an approved personal installation."""
import asyncio
import base64
import hashlib
import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.services._common import require_self_employee, utcnow
from app.core.database import get_db
from app.models.entities import AttendanceEvidenceArtifact as Artifact, PersonalBinding
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.attendance_evidence_service import _local_path
from app.services.audit_service import log_audit
from app.services.storage_profile_service import build_s3_client, get_target_for_profile_id

router = APIRouter(prefix="/photo-archive", tags=["Operational photos"])


async def owner_query(db, request, ctx):
    audience, _, binding = request.state.session_scope
    if ctx.is_client_viewer or ctx.is_auditor or audience != "mobile" or not binding:
        raise HTTPException(403)
    employee = await require_self_employee(db, ctx)
    if not await db.scalar(select(PersonalBinding.id).where(
            PersonalBinding.id == binding, PersonalBinding.organization_id == ctx.organization_id,
            PersonalBinding.user_id == ctx.user.id, PersonalBinding.employee_id == employee.id,
            PersonalBinding.state == "active", PersonalBinding.purpose == "personal")):
        raise HTTPException(403)
    return select(Artifact).where(Artifact.organization_id == ctx.organization_id,
                                 Artifact.employee_id == employee.id, Artifact.retention_expires_at > utcnow())


def metadata(row):
    proof = row.watermark_json.get("proof_id", "")
    return dict(artifact=row.id, id=proof if re.fullmatch(r"att-[0-9]+-[0-9a-f]+", proof) else str(row.id),
                at=row.captured_at, expires=row.retention_expires_at, site=row.office_name_snapshot or "-",
                activity="Absen Masuk" if row.artifact_type == "clock_in_selfie" else "Absen Pulang")


@router.get("")
async def available(request: Request, response: Response, ctx: TenantContext = Depends(get_tenant_context),
                    db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    query = await owner_query(db, request, ctx)
    return [metadata(row) for row in await db.scalars(query.order_by(Artifact.captured_at.desc()).limit(500))]


@router.get("/{artifact_id}")
async def restore(artifact_id: UUID, request: Request, response: Response,
                  ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    query = await owner_query(db, request, ctx)
    row = await db.scalar(query.where(Artifact.id == artifact_id))
    if not row:
        raise HTTPException(404)
    if row.storage_backend == "local":
        path = _local_path(row.storage_key).resolve()
        if not path.is_relative_to(_local_path("").resolve()) or not path.is_file():
            raise HTTPException(404)
        data = await asyncio.to_thread(path.read_bytes)
    else:
        target = await get_target_for_profile_id(db, row.storage_profile_id)

        def fetch():
            with build_s3_client(target).get_object(Bucket=target.bucket, Key=row.storage_key)["Body"] as stream:
                return stream.read()

        data = await asyncio.to_thread(fetch)
    if not row.sha256 or hashlib.sha256(data).hexdigest() != row.sha256:
        raise HTTPException(409, "Integritas foto tidak dapat dikonfirmasi.")
    await log_audit(db, ctx, action="attendance.evidence_restored", resource_type="attendance_evidence",
                    resource_id=row.id, request=request)
    result = dict(**metadata(row), photo=base64.b64encode(data).decode())
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result
