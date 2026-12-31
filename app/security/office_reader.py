"""Trusted worker boundary. Actor and tenant must come from an authorized job."""
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def read_office_directory(engine: AsyncEngine, *, actor_id: UUID, organization_id: UUID):
    async with engine.begin() as connection:
        await connection.execute(text("SET LOCAL ROLE attendance_office_reader"))
        await connection.execute(text("""
            SELECT set_config('attendance.reader_actor', :actor, true),
                   set_config('attendance.reader_org', :org, true)
        """), {"actor": str(actor_id), "org": str(organization_id)})
        rows = await connection.execute(text(
            "SELECT id, organization_id, name, code FROM public.offices ORDER BY name, id"
        ))
        return rows.mappings().all()
