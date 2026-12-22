from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.cleaning.schemas import (
    CleaningAreaAssignmentCreate,
    CleaningAreaCreate,
    CleaningIssueCreate,
    CleaningIssueUpdate,
)


def test_cleaning_area_input_is_normalized_and_rejects_duplicate_checklist_codes():
    area = CleaningAreaCreate(
        office_id=uuid4(),
        code=" LOBBY ",
        name=" Lobby Utama ",
        checklist_items=[{"code": "floor", "label": " Lantai bersih "}],
    )

    assert area.code == "LOBBY"
    assert area.name == "Lobby Utama"
    assert area.checklist_items[0].label == "Lantai bersih"

    with pytest.raises(ValidationError):
        CleaningAreaCreate(
            office_id=uuid4(),
            code="LOBBY",
            name="Lobby Utama",
            checklist_items=[
                {"code": "floor", "label": "Lantai"},
                {"code": "floor", "label": "Lantai dua"},
            ],
        )


def test_cleaning_assignment_requires_timezone_aware_schedule():
    start = datetime(2026, 12, 1, 8, 0)
    with pytest.raises(ValidationError):
        CleaningAreaAssignmentCreate(
            cleaning_area_id=uuid4(),
            roster_assignment_id=uuid4(),
            planned_start=start,
            planned_end=start + timedelta(hours=1),
        )

    assignment = CleaningAreaAssignmentCreate(
        cleaning_area_id=uuid4(),
        roster_assignment_id=uuid4(),
        planned_start=start.replace(tzinfo=timezone.utc),
        planned_end=(start + timedelta(hours=1)).replace(tzinfo=timezone.utc),
    )
    assert assignment.planned_end > assignment.planned_start


def test_cleaning_issue_requires_content_and_resolution_note():
    with pytest.raises(ValidationError):
        CleaningIssueCreate(
            area_assignment_id=uuid4(),
            title=" ",
            description=" ",
            idempotency_key="issue-key-001",
        )
    with pytest.raises(ValidationError):
        CleaningIssueUpdate(status="resolved", resolution_note=" ")



def test_environment_s3_cleaning_photo_can_be_signed(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from app.services import photo_storage

    async def target_for_profile(db, profile_id):
        assert profile_id is None
        return "environment-s3"

    def sign(target, backend, key):
        assert (target, backend, key) == ("environment-s3", "s3", "cleaning/test.jpg")
        return "https://private.example.invalid/signed"

    monkeypatch.setattr(photo_storage, "get_target_for_profile_id", target_for_profile)
    monkeypatch.setattr(photo_storage, "signed_url_for", sign)
    activity = SimpleNamespace(activity_type="photo", created_at=datetime.now(timezone.utc), payload={"photo": {
        "backend": "s3", "storage_key": "cleaning/test.jpg", "storage_profile_id": None,
    }})
    assert asyncio.run(photo_storage.activity_photo_url(None, activity)) == "https://private.example.invalid/signed"
