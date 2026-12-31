"""Photo reference checks shared by upload commits and retention jobs."""

from sqlalchemy import select, text

from app.models.entities import AttendanceEvidenceArtifact, CleaningActivity, PatrolScan


async def lock_media_key(db, key: str) -> None:
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


async def media_key_is_referenced(db, key: str, *, exclude_activity_id=None, exclude_scan_id=None, exclude_artifact_id=None) -> bool:
    attendance = select(AttendanceEvidenceArtifact.id).where(AttendanceEvidenceArtifact.storage_key == key)
    if exclude_artifact_id is not None:
        attendance = attendance.where(AttendanceEvidenceArtifact.id != exclude_artifact_id)
    patrol = select(PatrolScan.id).where(PatrolScan.photo_storage_key == key, PatrolScan.photo_expired_at.is_(None))
    cleaning = select(CleaningActivity.id).where(
        CleaningActivity.payload["photo"]["storage_key"].as_string() == key,
        CleaningActivity.payload["photo"]["expired_at"].as_string().is_(None),
    )
    if exclude_activity_id is not None:
        cleaning = cleaning.where(CleaningActivity.id != exclude_activity_id)
    if exclude_scan_id is not None:
        patrol = patrol.where(PatrolScan.id != exclude_scan_id)
    return bool(await db.scalar(select(attendance.exists() | patrol.exists() | cleaning.exists())))
