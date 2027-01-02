"""External portal identities are independent of provider employee records."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.release_features import portal_company_enabled
from app.core.security import hash_password
from app.core.timezones import local_zone
from app.models.entities import (
    ClientCompany,
    ClientCompanyUser,
    Employee,
    Office,
    RefreshToken,
    Role,
    User,
    UserRole,
)
from app.models.entities import ClientServiceContract as Contract
from app.models.pic import PicRequest as P
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas.account import validate_strong_password
from app.services.audit_service import log_audit

router = APIRouter(prefix="/client-portal/pic", tags=["PIC"])
DB = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Reason = Annotated[str, Field(min_length=3, max_length=250)]


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contract_id: UUID
    operation: Literal["create", "delegate", "change", "replace", "revoke"]
    target_id: UUID | None = None
    profile: Literal["main", "operations", "site", "finance", "auditor", "viewer"]
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    starts: date
    ends: date | None = None
    reason: Reason


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["approve", "reject", "revoke"]
    reason: Reason
    password: SecretStr | None = None
    destination: UUID | None = None


def day(office):
    return datetime.now(UTC).astimezone(local_zone(office.timezone)).date()


async def permitted_ids(db, user_id):
    rows = (
        await db.execute(
            select(P, Office)
            .join(Contract, Contract.id == P.contract_id)
            .join(Office, Office.id == Contract.office_id)
            .where(P.user_id == user_id)
        )
    ).all()
    if not rows:
        return None
    allowed = set()
    for grant, office in rows:
        today = day(office)
        if grant.status != "approved" or grant.starts > today or grant.ends and grant.ends < today:
            continue
        if grant.operation == "delegate":
            source = await db.scalar(
                select(P)
                .join(User, User.id == P.user_id)
                .where(
                    P.id == grant.source_id,
                    P.user_id == grant.author_id,
                    P.status == "approved",
                    P.contract_id == grant.contract_id,
                    P.profile == "main",
                    User.is_active,
                    User.deleted_at.is_(None),
                )
            )
            if not source or source.ends and source.ends < today:
                continue
        allowed.add(grant.contract_id)
    return allowed


def admin(ctx):
    if ctx.is_client_viewer or not (
        ctx.is_super_admin
        or any(
            g.name == "hr_admin" and not g.office_id and g.organization_id == ctx.organization_id
            for g in ctx.grants
        )
    ):
        raise ForbiddenError("Perlu administrator penyedia")
    ctx.assert_read_only()


def contracts(ctx):
    query = (
        select(Contract, Office, ClientCompany)
        .select_from(Contract)
        .join(Office, Office.id == Contract.office_id)
        .join(ClientCompany, ClientCompany.id == Contract.client_company_id)
        .where(
            Office.organization_id == Contract.organization_id,
            ClientCompany.organization_id == Contract.organization_id,
        )
    )
    if not ctx.is_super_admin:
        query = query.where(Contract.organization_id == ctx.organization_id)
    if ctx.is_client_viewer:
        query = query.where(Contract.id == ctx.pic_contract_id)
    else:
        admin(ctx)
    return query


def active(c, o, company):
    return (
        c.status == company.status == o.status == "active"
        and not o.deleted_at
        and c.start_date <= day(o)
        and (not c.end_date or day(o) <= c.end_date)
    )


async def main(db, ctx, c, o, company):
    if not ctx.is_client_viewer:
        return None
    if not active(c, o, company) or not portal_company_enabled(company.id):
        raise ForbiddenError("Portal tidak tersedia")
    grant = await db.scalar(
        select(P).where(
            P.contract_id == c.id,
            P.user_id == ctx.user.id,
            P.status == "approved",
            P.profile == "main",
        )
    )
    if not grant or not await db.scalar(
        select(ClientCompanyUser.user_id).where(
            ClientCompanyUser.user_id == ctx.user.id,
            ClientCompanyUser.client_company_id == company.id,
            ClientCompanyUser.organization_id == c.organization_id,
        )
    ):
        raise ForbiddenError("Perlu PIC Utama")
    return grant


@router.get("")
async def listing(db: DB, ctx: Actor, response: Response, office_id: UUID | None = None):
    response.headers["Cache-Control"] = "private, no-store"
    query = contracts(ctx)
    if office_id:
        query = query.where(Contract.office_id == office_id)
    elif not ctx.is_client_viewer:
        raise ValidationError("Pilih lokasi")
    options = []
    owners = {}
    for c, o, company in await db.execute(query):
        await main(db, ctx, c, o, company)
        owners[c.id] = company.id
        options.append(
            {
                "id": c.id,
                "label": f"{company.name} · {o.name} · {c.service_line} · {c.start_date}",
                "today": day(o),
                "active": active(c, o, company),
            }
        )
    destinations = []
    if owners and not ctx.is_client_viewer:
        for candidate, office, company in await db.execute(
            contracts(ctx).where(Contract.client_company_id.in_(set(owners.values())))
        ):
            if active(candidate, office, company):
                destinations.append(
                    {
                        "id": candidate.id,
                        "label": f"{office.name} · {candidate.service_line} · {candidate.start_date}",
                        "sources": [
                            key
                            for key, owner in owners.items()
                            if owner == company.id and key != candidate.id
                        ],
                    }
                )
    rows = await db.scalars(
        select(P).where(P.contract_id.in_([v["id"] for v in options])).order_by(P.created_at.desc())
    )
    return {
        "contracts": options,
        "destinations": destinations,
        "admin": not ctx.is_client_viewer,
        "requests": [
            {
                k: getattr(p, k)
                for k in (
                    "id",
                    "contract_id",
                    "email",
                    "full_name",
                    "profile",
                    "operation",
                    "starts",
                    "ends",
                    "reason",
                    "status",
                    "decision",
                )
            }
            for p in rows
            if not ctx.is_client_viewer or p.status == "approved" or p.author_id == ctx.user.id
        ],
    }


async def persist(db, ctx, c, p, request, action):
    try:
        await db.flush()
        await log_audit(
            db,
            ctx,
            action="portal.pic_" + action,
            resource_type="portal_pic",
            resource_id=p.id,
            organization_id=c.organization_id,
            request=request,
            after={
                "contract_id": str(c.id),
                "operation": p.operation,
                "profile": p.profile,
                "status": p.status,
            },
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Akun atau profil bertabrakan") from exc
    return {"id": p.id, "status": p.status}


async def get_contract(db, ctx, key):
    row = (await db.execute(contracts(ctx).where(Contract.id == key).with_for_update())).first()
    if not row:
        raise ForbiddenError("Kontrak di luar cakupan")
    return row


async def current_target(db, ctx, c, p):
    if p.operation in {"create", "delegate"}:
        if p.target_id:
            raise ValidationError("Pilih pengguna baru")
        return None
    target = await db.scalar(
        select(P)
        .join(Contract, Contract.id == P.contract_id)
        .where(
            P.id == p.target_id,
            P.status == "approved",
            Contract.client_company_id == c.client_company_id,
            Contract.organization_id == c.organization_id,
        )
        .with_for_update(of=P)
    )
    if not target or (ctx.is_client_viewer and target.contract_id != c.id):
        raise ConflictError("Profil tujuan tidak tersedia")
    if p.operation in {"change", "revoke"} and target.email != p.email:
        raise ValidationError("Email harus sesuai profil")
    if target.operation == "delegate" and p.operation != "revoke":
        raise ValidationError("Cabut pelimpahan sebelum mengubah akun")
    return target


def check_dates(p, c, o):
    if p.operation == "revoke":
        return
    if (
        p.starts < c.start_date
        or p.starts > day(o)
        and p.operation != "delegate"
        or p.ends
        and (p.ends < p.starts or p.ends < day(o))
        or c.end_date
        and (p.starts > c.end_date or p.ends and p.ends > c.end_date)
    ):
        raise ValidationError("Periksa masa akses dan kontrak")
    if p.operation == "delegate" and (not p.ends or p.profile != "main"):
        raise ValidationError("Pelimpahan PIC Utama harus memiliki tanggal akhir")


@router.post("", status_code=201)
async def propose(body: Proposal, db: DB, ctx: Actor, request: Request):
    c, o, company = await get_contract(db, ctx, body.contract_id)
    source = await main(db, ctx, c, o, company)
    if body.operation != "revoke" and not active(c, o, company):
        raise ForbiddenError("Kontrak tidak aktif")
    if body.operation == "delegate" and (not source or source.operation == "delegate"):
        raise ForbiddenError("Pelimpahan diajukan PIC Utama")
    if source and source.operation == "delegate" and body.profile == "main":
        raise ForbiddenError("Penerima pelimpahan tidak dapat mengubah PIC Utama")
    p = P(
        **body.model_dump(exclude={"email"}),
        email=body.email.lower(),
        author_id=ctx.user.id,
        source_id=source.id if source else None,
        status="pending",
    )
    check_dates(p, c, o)
    target = await current_target(db, ctx, c, p)
    if source and source.operation == "delegate" and target and target.profile == "main":
        raise ForbiddenError("Penerima pelimpahan tidak dapat mengubah PIC Utama")
    db.add(p)
    return await persist(db, ctx, c, p, request, "requested")


async def retire(db, p, *, changing=False):
    user = await db.scalar(select(User).where(User.id == p.user_id).with_for_update())
    if (
        not user
        or changing
        and (not user.is_active or user.deleted_at)
        or await db.scalar(select(Employee.id).where(Employee.user_id == user.id))
        or await db.scalar(
            select(UserRole.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user.id, Role.name != "client_viewer")
        )
    ):
        raise ConflictError("Identitas tidak lagi khusus portal")
    user.token_version += 1
    user.is_active = False
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.execute(
        delete(UserRole).where(
            UserRole.user_id == user.id,
            UserRole.role_id.in_(select(Role.id).where(Role.name == "client_viewer")),
        )
    )
    await db.execute(delete(ClientCompanyUser).where(ClientCompanyUser.user_id == user.id))
    p.status = "revoked"
    for delegated in (
        await db.scalars(
            select(P)
            .where(P.source_id == p.id, P.status == "approved", P.operation == "delegate")
            .with_for_update()
        )
    ).all():
        await retire(db, delegated)
    await db.flush()
    return user


async def issue_user(db, p, c, password):
    if not password:
        raise ValidationError("Isi sandi awal yang kuat")
    try:
        value = validate_strong_password(password.get_secret_value())
    except ValueError as exc:
        raise ValidationError(
            "Sandi minimal 12 karakter, huruf besar, kecil, angka dan simbol"
        ) from exc
    if len(value) > 128 or await db.scalar(select(User.id).where(User.email == p.email)):
        raise ConflictError("Identitas baru tidak dapat digunakan")
    user = User(
        organization_id=c.organization_id,
        email=p.email,
        full_name=p.full_name,
        password_hash=hash_password(value),
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Identitas telah dipakai") from exc
    return user


@router.post("/{key}")
async def decide(key: UUID, body: Decision, db: DB, ctx: Actor, request: Request):
    admin(ctx)
    cid = await db.scalar(select(P.contract_id).where(P.id == key))
    c, o, company = await get_contract(db, ctx, cid)
    p = await db.scalar(select(P).where(P.id == key).with_for_update())
    if body.action == "revoke":
        if p.status != "approved":
            raise ConflictError("Profil tidak aktif")
        await retire(db, p)
    elif p.status != "pending":
        raise ConflictError("Permintaan sudah diproses")
    elif body.action == "reject":
        p.status = "rejected"
    else:
        if p.source_id:
            if not portal_company_enabled(company.id) or not active(c, o, company):
                raise ConflictError("Kontrak pengaju sudah tidak aktif")
            source = await db.scalar(
                select(P)
                .join(User, User.id == P.user_id)
                .where(
                    P.id == p.source_id,
                    P.user_id == p.author_id,
                    P.profile == "main",
                    P.status == "approved",
                    P.contract_id == c.id,
                    User.is_active,
                    User.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if (
                not source
                or source.ends
                and (source.ends < day(o) or p.operation == "delegate" and p.ends > source.ends)
            ):
                raise ConflictError("Kewenangan pengaju berubah")
        if body.destination:
            if p.operation != "change":
                raise ValidationError("Tujuan hanya untuk perubahan profil")
            destination, local, customer = await get_contract(db, ctx, body.destination)
            if customer.id != company.id or destination.organization_id != c.organization_id:
                raise ForbiddenError("Lokasi tujuan di luar klien")
            c, o, company = destination, local, customer
            p.contract_id = c.id
            p.starts = day(o)
        check_dates(p, c, o)
        target = await current_target(db, ctx, c, p)
        old = await retire(db, target, changing=p.operation == "change") if target else None
        if p.operation == "revoke":
            p.status = "completed"
        else:
            if not active(c, o, company):
                raise ForbiddenError("Kontrak tidak aktif")
            user = old if p.operation == "change" else await issue_user(db, p, c, body.password)
            if user.deleted_at or user.organization_id != c.organization_id:
                raise ConflictError("Identitas tidak tersedia")
            user.is_active = True
            user.full_name = p.full_name
            role = await db.scalar(select(Role.id).where(Role.name == "client_viewer"))
            db.add(
                UserRole(
                    user_id=user.id,
                    organization_id=c.organization_id,
                    office_id=c.office_id,
                    role_id=role,
                )
            )
            db.add(
                ClientCompanyUser(
                    organization_id=c.organization_id,
                    client_company_id=company.id,
                    user_id=user.id,
                    driver_role="viewer",
                )
            )
            p.user_id = user.id
            p.status = "approved"
    p.reviewer_id = ctx.user.id
    p.decision = body.reason
    p.decided_at = datetime.now(UTC)
    return await persist(db, ctx, c, p, request, body.action)
