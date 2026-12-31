import asyncio
import os
import shutil
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.web_security import session
from app.backups import vault as v
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import hash_token, verify_password
from app.models.entities import WebChallenge
from app.permissions.context import TenantContext
from app.permissions.dependencies import require_super_admin
from app.services.web_factors import require_export_verification


async def admin(
    ctx: Annotated[TenantContext, Depends(require_super_admin)],
    pair: Annotated[tuple, Depends(session)],
):
    if pair[1].mfa_method != "webauthn":
        raise HTTPException(403, "Super Admin global dengan passkey diperlukan.")
    return ctx


Admin = Annotated[TenantContext, Depends(admin)]
DB = Annotated[AsyncSession, Depends(get_db)]
router = APIRouter(prefix="/admin/database-backups", dependencies=[Depends(admin)])


def actor(request, ctx):
    return {"actor": str(ctx.user.id), "ip": request.client.host if request.client else None}


def busy():
    return (v.ROOT / "running").exists() or (v.ROOT / "job").exists()


def ready():
    return v.configured() and time.time() - v.read_state("heartbeat", 0) < 60


def available():
    if busy() or not ready():
        raise HTTPException(409, "Worker belum siap atau sedang menjalankan proses lain.")


@router.get("")
def status():
    if not v.configured():
        raise HTTPException(503, "Periksa kunci cadangan dan izin folder pada host.")
    return {
        "files": v.inventory(),
        "events": v.history(),
        "schedule": v.read_state("schedule", "02:00"),
        "free": shutil.disk_usage(v.ROOT).free,
        "ready": ready() or busy(),
        "progress": v.read_state("progress", "Menunggu worker") if busy() else None,
        "result": v.read_state("result"),
    }


class Schedule(BaseModel):
    at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


@router.post("/schedule")
def schedule(payload: Schedule, request: Request, ctx: Admin):
    with v.exclusive():
        available()
        v.write_state("schedule", payload.at)
        v.audit(actor(request, ctx), "Jadwal", payload.at)


@router.post("/manual", status_code=202)
def manual(request: Request, ctx: Admin):
    with v.exclusive():
        available()
        v.write_state("job", {"actor": actor(request, ctx), "kind": "Manual", "name": ""})


class File(BaseModel):
    name: str = Field(max_length=100)


class Confirmation(File):
    ticket: UUID
    phrase: str = Field(max_length=40)
    password: SecretStr = Field(max_length=512)


def archive_version(name):
    stat = v.archive(name).stat()
    return (stat.st_ino, stat.st_size, stat.st_mtime_ns)


def scope(request, name, version):
    return hash_token(f"restore:{request.state.session_scope[1]}:{name}:{version}")


@router.post("/confirm")
async def confirm(payload: File, request: Request, ctx: Admin, db: DB):
    available()
    v.archive(payload.name)
    await enforce_rate_limit(f"restore:{ctx.user.id}", 5, 60, fail_closed=True)
    from app.services.independent_review import require_review
    version = archive_version(payload.name)
    await require_review(db, ctx, "Pemulihan database", payload.name,
                         version, payload.name, global_only=True, consume=False)
    ticket = uuid4()
    db.add(
        WebChallenge(
            id=ticket,
            user_id=ctx.user.id,
            organization_id=ctx.organization_id,
            scope=scope(request, payload.name, version),
            state={},
            expires_at=datetime.now(UTC) + timedelta(minutes=3),
        )
    )
    await db.commit()
    return {"ticket": ticket}


@router.post("/restore", status_code=202)
async def restore(payload: Confirmation, request: Request, ctx: Admin, db: DB):
    who = actor(request, ctx)
    version = archive_version(payload.name)
    try:
        ticket = await db.scalar(
            delete(WebChallenge)
            .where(
                WebChallenge.id == payload.ticket,
                WebChallenge.user_id == ctx.user.id,
                WebChallenge.scope == scope(request, payload.name, version),
                WebChallenge.expires_at > func.now(),
            )
            .returning(WebChallenge.id)
        )
        if not ticket:
            raise HTTPException(403, "Konfirmasi pertama tidak valid atau kedaluwarsa.")
        await require_export_verification(db, ctx, request, mandatory=True)
        if payload.phrase != "RESTORE DATABASE" or not await asyncio.to_thread(
            verify_password, payload.password.get_secret_value(), ctx.user.password_hash
        ):
            raise HTTPException(403, "Konfirmasi atau kata sandi salah.")
        from app.services.independent_review import require_review
        await require_review(db, ctx, "Pemulihan database", payload.name,
                             version, payload.name, global_only=True)
        await db.commit()
        with v.exclusive():
            available()
            if archive_version(payload.name) != version:
                raise HTTPException(409, "Cadangan berubah. Ulangi konfirmasi.")
            v.audit(who, "Restore", payload.name, "Dikonfirmasi")
            v.write_state(
                "job",
                {
                    "actor": who,
                    "kind": "Restore",
                    "name": payload.name,
                    "authorization": {
                        "version": ctx.user.token_version,
                        "archive_version": list(version),
                        "family": str(request.state.session_scope[1]),
                        "expires": int(time.time()) + 120,
                    },
                },
            )
    except (HTTPException, v.Problem):
        v.audit(who, "Restore", payload.name, "Ditolak")
        raise


@router.post("/delete")
async def remove(payload: File, request: Request, ctx: Admin, db: DB):
    await require_export_verification(db, ctx, request, mandatory=True)
    with v.exclusive():
        available()
        v.archive(payload.name).unlink()
        v.audit(actor(request, ctx), "Hapus", payload.name)


@router.post("/download")
async def download(payload: File, request: Request, ctx: Admin, db: DB):
    await require_export_verification(db, ctx, request, mandatory=True)
    from app.services.independent_review import require_review
    version = archive_version(payload.name)
    await require_review(db, ctx, "Unduh database", payload.name, version, payload.name, global_only=True)
    await db.commit()
    with v.exclusive():
        path = v.archive(payload.name)
        if archive_version(payload.name) != version:
            raise HTTPException(409, "Cadangan berubah.")
        v.audit(actor(request, ctx), "Unduh", payload.name)
        stream = path.open("rb")

    def blocks():
        with stream:
            while chunk := stream.read(v.CHUNK):
                yield chunk

    return StreamingResponse(
        blocks(),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{path.name}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/upload/{upload_id}")
async def upload(
    upload_id: UUID,
    request: Request,
    ctx: Admin,
    db: DB,
    offset: int = 0,
    final: bool = False,
):
    # Small sequential chunks keep multipart buffers out of the web proxy.
    who = actor(request, ctx)
    path = v.ROOT / f".upload-{ctx.user.id}-{upload_id}"
    await db.commit()
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > 4 * v.CHUNK:
            raise HTTPException(413, "Potongan terlalu besar.")
        data.extend(block)
    with v.exclusive():
        available()
        if (
            offset < 0
            or (path.stat().st_size if path.exists() else 0) != offset
            or path.is_symlink()
        ):
            raise HTTPException(409, "Urutan unggahan salah.")
        v.check_space(len(data))
        with os.fdopen(os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600), "ab") as out:
            out.write(data)
        if final:
            try:
                with path.open("rb") as source:
                    stamp, _ = await asyncio.to_thread(v.decrypt, source)
                if not time.time() - 14 * v.DAY <= stamp <= time.time() + 60:
                    raise v.Problem("Cadangan di luar masa retensi 14 hari.")
                name = f"{stamp}-Upload-{uuid4().hex}.dump"
                path.rename(v.ROOT / name)
                v.audit(who, "Upload", name)
                return {"name": name}
            except (InvalidTag, ValueError, OSError, v.Problem):
                path.unlink(missing_ok=True)
                v.audit(who, "Upload", result="Ditolak")
                raise HTTPException(
                    400, "Arsip rusak, kunci berbeda atau di luar retensi."
                ) from None
    return {"offset": offset + len(data)}
