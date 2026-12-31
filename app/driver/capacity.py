"""Count dated commitments, including approved placements awaiting activation."""
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import or_, select

from app.models.entities import DriverPlacement


def overflow(policies, periods, start, end=date.max):
    changes = Counter()
    for first, last in periods:
        first, last = max(first, start), min(last or date.max, end)
        if first <= last:
            changes[first] += 1
            if last < end:
                changes[last + timedelta(days=1)] -= 1
    limits = {date.fromisoformat(p["effective"]): p["positions"] for p in policies or []}
    count = limit = 0
    for day in sorted(set(changes) | set(limits)):
        if day > end:
            break
        limit = limits.get(day, limit)
        count += changes[day]
        if day >= start and count > limit:
            return day


async def conflict_day(db, contract, start, extra=None, policies=None):
    rows = await db.execute(select(DriverPlacement.contract_ids, DriverPlacement.start_date,
        DriverPlacement.end_date).where(
        DriverPlacement.organization_id == contract.organization_id,
        DriverPlacement.client_id == contract.client_company_id,
        or_(DriverPlacement.end_date.is_(None), DriverPlacement.end_date >= start)))
    periods = [(first,last) for ids,first,last in rows if str(contract.id) in ids]
    if extra:
        periods.append(extra)
    return overflow(policies if policies is not None else contract.driver_policies,
                    periods, start, contract.end_date or date.max)
