import asyncio

from app.core.database import AsyncSessionLocal
from app.services.attendance_evidence_service import prune_expired_evidence


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await prune_expired_evidence(db)
        await db.commit()
    print(f"Evidence retention cleanup: scanned={result['scanned']} deleted={result['deleted']} failed={result['failed']}")
    if result["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
