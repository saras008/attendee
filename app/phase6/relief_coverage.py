"""A change of guard keeps both attendance histories but occupies a single live slot."""

from sqlalchemy import or_, select

from app.models.entities import RosterHandover


async def relief_links(db, running_ids, sites):
    if not running_ids:
        return {}
    h = RosterHandover
    rows = await db.execute(
        select(h.incoming_assignment_id, h.outgoing_assignment_id).where(
            h.office_id.in_(sites),
            h.metadata_json["midshift"].as_boolean().is_(True),
            h.incoming_assignment_id.is_not(None),
            or_(
                h.outgoing_assignment_id.in_(running_ids), h.incoming_assignment_id.in_(running_ids)
            ),
        )
    )
    return dict(rows.all())


def live_slots(entries, links, now):
    """Collapse only scoped handover participants. Never pull another team's record."""
    if not links:
        return [row for _, row, _ in entries]
    unrelated = []
    slots = {}
    linked = set(links) | set(links.values())
    for duty, row, record in entries:
        if duty not in linked:
            unrelated.append(row)
            continue
        root = duty
        visited = set()
        while root in links and root not in visited:
            visited.add(root)
            root = links[root]
        key = (row["office_id"], row["destination_id"], row["service_line"], row["shift_id"], root)
        if record and (
            record.actual_check_in > now
            or (record.actual_check_out and record.actual_check_out <= now)
        ):
            row = {**row, "status": "not_checked_in"}
        existing = slots.get(key)
        if not existing:
            slots[key] = row
            continue

        # Valid attendance takes precedence during an overlap. In a gap,
        # the incoming duty is the one awaiting a check-in.
        def priority(item):
            return (
                item["status"] == "present",
                item["status"] == "pending_review",
                item["starts_at"],
            )

        selected = max((existing, row), key=priority)
        slots[key] = {
            **selected,
            "additional_bko": existing["additional_bko"] or row["additional_bko"],
        }
    return unrelated + list(slots.values())
