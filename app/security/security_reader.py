"""Security counters for trusted jobs using a dedicated non-owner login."""
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def security_counts(engine: AsyncEngine, *, actor_id: UUID, organization_id: UUID):
    async with engine.begin() as conn:
        await conn.execute(text("SET LOCAL ROLE attendance_security_reader"))
        await conn.execute(text("""
            SELECT set_config('attendance.reader_actor', :actor, true),
                   set_config('attendance.reader_org', :org, true)
        """), {"actor": str(actor_id), "org": str(organization_id)})
        row = await conn.execute(text("""
            SELECT (SELECT count(id) FROM public.web_browsers) AS browsers,
                   (SELECT count(id) FROM public.device_notices) AS notices,
                   (SELECT count(id) FROM public.audit_logs) AS events
        """))
        return dict(row.mappings().one())
