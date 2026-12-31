"""Separate web queue, sharing the mobile attendance decision service."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services import approval_service as approvals
from app.attendance.services import time_corrections as corrections
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context

router = APIRouter(prefix="/attendance", tags=["Attendance"])
Database = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
Version = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Proposal(BaseModel, extra="forbid"):
    actual_check_in: AwareDatetime | None = None
    actual_check_out: AwareDatetime | None = None
    original_check_in: AwareDatetime
    original_check_out: AwareDatetime | None
    review_version: Version
    reason: Text
    evidence: Text


class Decision(BaseModel, extra="forbid"):
    decision: Literal["approve", "reject", "clarify"]
    comments: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = (
        None
    )
    review_version: Version


class Clarification(BaseModel, extra="forbid"):
    comments: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)
    ]
    review_version: Version


@router.get("/time-corrections")
async def queue(
    ctx: Actor,
    db: Database,
    record_id: UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return await corrections.queue(db, ctx, record_id, page, page_size)


@router.get("/records/{record_id}/time-corrections")
async def history(record_id: UUID, ctx: Actor, db: Database):
    return await corrections.queue(db, ctx, record_id)


@router.post("/records/{record_id}/time-corrections", status_code=201)
async def propose(record_id: UUID, payload: Proposal, ctx: Actor, db: Database):
    item = await corrections.propose(db, ctx, record_id, payload)
    result = {"id": item.id, "status": item.approval_status}
    await db.commit()
    return result


@router.post("/time-corrections/{correction_id}/review")
async def decide(correction_id: UUID, payload: Decision, ctx: Actor, db: Database):
    item = await approvals.review_correction(
        db,
        corrections.reviewer(ctx),
        correction_id=correction_id,
        approve=payload.decision == "approve",
        clarify=payload.decision == "clarify",
        comments=payload.comments,
        expected_version=payload.review_version,
    )
    result = {"id": item.id, "status": item.approval_status}
    await db.commit()
    return result


@router.post("/records/{record_id}/clarification")
async def clarify(record_id: UUID, payload: Clarification, ctx: Actor, db: Database):
    await corrections.clarify_record(db, ctx, record_id, payload)
    await db.commit()
    return {"id": record_id, "status": "pending"}
