"""Operator-only onboarding. Verify identity and independent email ownership before use."""
import argparse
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


async def provision(org, account, address, code):
    async with AsyncSessionLocal() as db:
        owner = await db.scalar(select(User).where(
            User.organization_id == org, User.id == account, User.is_active.is_(True)).with_for_update())
        if not owner:
            raise SystemExit("Account unavailable")
        profile = await db.get(SecurityProfile, account)
        if not profile:
            profile = SecurityProfile(user_id=account, organization_id=org, verified_email=address)
            db.add(profile)
        elif profile.verified_email != address or profile.credential or not code:
            raise SystemExit("Cannot replace an existing contact or passkey")
        if code:
            profile.enrollment_hash = hash_token(code)
            profile.enrollment_until = datetime.now(timezone.utc) + timedelta(minutes=15)
        await log_audit(db, None, organization_id=org, resource_type="user", resource_id=account,
                        action="security.onboarding_issued" if code else "security.contact_verified")
        await db.commit()


if __name__ == "__main__":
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
