"""Activate approved Cleaning standards in each site's local calendar."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.cleaning.standards import activate_due
from app.core.database import AsyncSessionLocal
from app.models.entities import CleaningStandardRollout, Office

logger = logging.getLogger(__name__)


async def run_once():
    latest_local_date = datetime.now(timezone.utc).date() + timedelta(days=1)
    async with AsyncSessionLocal() as db:
        ids = list(await db.scalars(select(CleaningStandardRollout.office_id).where(
            CleaningStandardRollout.status == "scheduled",
            CleaningStandardRollout.effective_date <= latest_local_date,
        ).distinct().order_by(CleaningStandardRollout.office_id)))
    for office_id in ids:
        try:
            async with AsyncSessionLocal() as db, db.begin():
                office = await db.get(Office, office_id)
                if office and office.status == "active" and office.deleted_at is None:
                    await activate_due(db, office)
        except Exception:
            logger.exception("Cleaning standard activation failed", extra={"office_id": str(office_id)})


async def run_periodically():
    while True:
        await asyncio.sleep(60)
        try:
            await run_once()
        except Exception:
            logger.exception("Cleaning standard activation scan failed")


if __name__ == "__main__":
    asyncio.run(run_once())
