from datetime import UTC, datetime
from uuid import uuid4

from app.phase6.dashboard_summary import _running_totals, site_run_stats
from app.security.database_roles import API, TABLES, WORKER, permissions

NOW = datetime(2027, 1, 2, 1, tzinfo=UTC)


def duty(shift, status="present", **kwargs):
    return {
        "employee_id": uuid4(),
        "service_line": "security",
        "shift_id": shift,
        "starts_at": NOW,
        "status": status,
        "grace_minutes": 5,
        "destination_id": None,
    } | kwargs


def target(shift, need=1, destination=None):
    return {
        "service_line": "security",
        "shift_id": shift,
        "minimum_people": need,
        "destination_id": destination,
    }


def test_approved_leave_does_not_reduce_demand_and_replacements_inherit_slots():
    shift = uuid4()
    rows = [duty(shift) for _ in range(8)] + [duty(shift, "on_leave") for _ in range(2)]
    policy = {"staffing_targets": [target(shift, 10)]}
    result = site_run_stats(rows, policy, NOW)
    assert (result["need"], result["shortfall"], result["coverage_pct"]) == (10, 2, 80)
    rows.extend([duty(shift, replacement_bko=True) for _ in range(2)])
    result = site_run_stats(rows, policy, NOW)
    assert (result["replacement_bko"], result["coverage_pct"]) == (2, 100)
    rows.append(duty(shift, "pending_review", additional_bko=True))
    result = site_run_stats(rows, policy, NOW)
    assert (result["need"], result["filled"], result["additional_bko"]) == (11, 10, 1)


def test_mixed_shifts_retain_estimated_demand_and_never_duplicate_a_person():
    first, second, post = uuid4(), uuid4(), uuid4()
    policy = {"staffing_targets": [target(first, 1, post), target(first), target(uuid4(), 20)]}
    assigned = duty(first, destination_id=post)
    rows = [assigned, duty(first), duty(second), duty(second, "on_leave")]
    for targets in (policy, {}):
        result = site_run_stats([*rows, dict(assigned)], targets, NOW)
        assert result["filled"] == 3
        assert result["need"] == (4 if targets else 5)
    total = _running_totals({1: site_run_stats(rows, policy, NOW)}, "UTC", NOW.date())
    assert total["basis"] == "mixed" and total["coverage_pct"] == 75
    assert total["target_sites"] == total["fallback_sites"] == 1


def test_wrong_post_never_fills_specific_target_even_with_extra_bko():
    shift, post = uuid4(), uuid4()
    rows = [duty(shift), duty(shift, destination_id=post, additional_bko=True)]
    result = site_run_stats(rows, {"staffing_targets": [target(shift, 1, post)]}, NOW)
    assert result["shortfall_by_service"] == {"security": 1}
    assert result["filled"] == 1


def test_runtime_grants_protect_digest_and_channel_integrity():
    for table in (
        "operations_cases",
        "operations_channels",
        "operations_deliveries",
        "shift_digests",
    ):
        assert table in TABLES
        grants = dict(permissions(table))
        assert "DELETE" not in grants[API] + grants[WORKER]
    assert dict(permissions("shift_digests"))[API] == ["SELECT"]
    assert dict(permissions("operations_channels"))[WORKER] == ["SELECT"]
    assert dict(permissions("operations_cases"))[WORKER] == ["SELECT", "UPDATE"]
    assert dict(permissions("operations_deliveries"))[WORKER] == ["SELECT", "INSERT", "UPDATE"]
