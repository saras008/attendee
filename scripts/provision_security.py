"""Operator-only onboarding. Verify identity and independent email ownership before use."""
import argparse
import secrets
import asyncio
from datetime import datetime, timedelta, timezone
from getpass import getpass
from uuid import UUID

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_token
from app.models.entities import SecurityProfile, User
from app.services.audit_service import log_audit


async def provision(org, account, address, code, origin=None):
    async with AsyncSessionLocal() as db:
        owner = await db.scalar(select(User).where(
            User.organization_id == org, User.id == account, User.is_active.is_(True)).with_for_update())
        if not owner:
            raise SystemExit("Account unavailable")
        profile = await db.get(SecurityProfile, account)
        if origin:
            from app.services.web_security import server
            from app.core.config import get_settings
            server(origin)
            if profile and profile.registered_at and (
                not profile.credential or origin == (profile.credential_origin or get_settings().web_mfa_origin)
                or origin in (profile.additional_keys or {})
            ):
                raise SystemExit("Faktor sudah terdaftar untuk portal ini.")
        if not profile:
            profile = SecurityProfile(user_id=account, organization_id=org, verified_email=address)
            db.add(profile)
        elif profile.verified_email != address or (profile.registered_at and not origin) or not code:
            raise SystemExit("Cannot replace an existing contact or passkey")
        if code:
            profile.enrollment_origin = origin
            profile.totp_seed = profile.totp_counter = None
            profile.enrollment_hash = hash_token(code)
            profile.enrollment_until = datetime.now(timezone.utc) + timedelta(minutes=15)
        await log_audit(db, None, organization_id=org, resource_type="user", resource_id=account,
                        action="security.onboarding_issued" if code else "security.contact_verified")
        await db.commit()


async def interactive(origin=None):
    from app.core.device_sessions import web_roles
    login = getpass("Email login akun web: ").strip().lower()
    async with AsyncSessionLocal() as db:
        owner = await db.scalar(select(User).where(User.email == login, User.is_active.is_(True)))
        if not owner or not await web_roles(db, owner):
            raise SystemExit("Akun web tidak tersedia")
        org, account = owner.organization_id, owner.id
    if input("Identitas dan kepemilikan alamat sudah diverifikasi secara independen? Ketik YA: ") != "YA":
        raise SystemExit("Verifikasi diperlukan")
    try:
        address = TypeAdapter(EmailStr).validate_python(getpass("Email terverifikasi: ").strip())
    except ValueError:
        raise SystemExit("Email tidak valid") from None
    ticket = secrets.token_urlsafe(32)
    await provision(org, account, address, ticket, origin)
    print("Kode satu kali (15 menit), sampaikan hanya ke pemilik akun:", ticket)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] in (["--interactive"], ["--interactive", "--extra-origin"], ["--interactive", "--primary-origin"]) and sys.stdin.isatty() and sys.stdout.isatty():
        from app.core.config import get_settings
        origin = get_settings().web_mfa_origin if "--primary-origin" in sys.argv else None
        if "--extra-origin" in sys.argv:
            origin = get_settings().web_mfa_extra_origin
            if not origin:
                raise SystemExit("Portal tambahan belum dikonfigurasi")
            print("Portal:", origin)
        asyncio.run(interactive(origin))
        raise SystemExit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization", required=True, type=UUID)
    parser.add_argument("--account", required=True, type=UUID)
    parser.add_argument("--passkey", action="store_true")
    args = parser.parse_args()
    if input("Identity and independent address verified outside the candidate device? Type YES: ") != "YES":
        raise SystemExit("Verification required")
    try:
        email = TypeAdapter(EmailStr).validate_python(getpass("Verified email: "))
    except ValueError:
        raise SystemExit("Invalid address") from None
    ticket = getpass("Random single-use enrollment code (32–128 characters): ") if args.passkey else None
    if args.passkey and not 32 <= len(ticket) <= 128:
        raise SystemExit("Invalid enrollment code length")
    asyncio.run(provision(args.organization, args.account, email, ticket))
