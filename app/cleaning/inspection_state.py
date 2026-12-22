from app.models.entities import CleaningActivity


def latest_decision(
    activities: list[CleaningActivity], checklist: CleaningActivity | None,
) -> CleaningActivity | None:
    if checklist is None:
        return None
    return next((
        activity for activity in activities
        if activity.activity_type == "inspection"
        and activity.payload.get("checklist_activity_id") == str(checklist.id)
        and activity.payload.get("decision")
    ), None)


def inspection_status(decision: CleaningActivity | None, complete: bool) -> str:
    if decision is not None:
        return decision.payload["decision"]
    return "pending" if complete else "not_ready"
