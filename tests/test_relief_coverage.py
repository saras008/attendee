from datetime import UTC, datetime
from types import SimpleNamespace

from app.phase6.dashboard_summary import site_run_stats
from app.phase6.relief_coverage import live_slots


def test_one_live_requirement_across_gap_and_overlap():
    def at(hour):
        return datetime(2037, 6, 1, hour, tzinfo=UTC)

    def entry(person, start, end):
        row = {
            "office_id": 1,
            "destination_id": 2,
            "service_line": "security",
            "shift_id": 3,
            "employee_id": person,
            "starts_at": at(start),
            "ends_at": at(19),
            "status": "present",
            "additional_bko": person == "A",
            "grace_minutes": 0,
        }
        record = SimpleNamespace(actual_check_in=at(start), actual_check_out=at(end))
        return (person, row, record)

    a, b = entry("A", 7, 12), entry("B", 13, 19)
    for hour, participants, filled in [
        (11, [a], 1),
        (12, [a], 0),
        (12, [a, b], 0),
        (13, [a, b], 1),
        (13, [entry("A", 7, 14), b], 1),
    ]:
        rows = live_slots(participants, {"B": "A"}, at(hour))
        stats = site_run_stats(rows, {}, at(hour))
        assert (stats["need"], stats["filled"], stats["shortfall"]) == (1, filled, 1 - filled)
        assert rows[0]["additional_bko"]
    assert live_slots([b], {"B": "A"}, at(13))[0]["employee_id"] == "B"
    assert len(live_slots([a, b], {}, at(13))) == 2
    assert a[1]["status"] == "present"
