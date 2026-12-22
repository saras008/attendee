from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession


async def paginate(db: AsyncSession, stmt: Select, page: int, page_size: int) -> tuple[list, int]:
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(await db.scalar(count_stmt) or 0)
    rows = (await db.scalars(stmt.limit(page_size).offset((page - 1) * page_size))).all()
    return list(rows), total


def pages(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size
