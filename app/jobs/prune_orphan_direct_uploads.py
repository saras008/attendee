import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import AttendanceEvidenceArtifact, CleaningActivity, PatrolScan, StorageProfile
from app.services.media_object_keys import is_versioned_photo_key
from app.services.media_references import lock_media_key, media_key_is_referenced
from app.services.storage_profile_service import _target_from_profile, build_s3_client


async def _referenced_keys(db: AsyncSession) -> set[tuple[str, str]]:
    referenced: set[tuple[str, str]] = set()
    artifacts = await db.scalars(select(AttendanceEvidenceArtifact).where(AttendanceEvidenceArtifact.storage_backend == "s3"))
    for artifact in artifacts.all():
        referenced.add((str(artifact.storage_profile_id or ""), artifact.storage_key))
    scans = (
        await db.scalars(
            select(PatrolScan).where(PatrolScan.photo_storage_key.is_not(None), PatrolScan.photo_expired_at.is_(None))
        )
    ).all()
    for scan in scans:
        if scan.photo_storage_key:
            referenced.add(
                (str(scan.photo_storage_profile_id or ""), scan.photo_storage_key)
            )

    activities = (
        await db.scalars(
            select(CleaningActivity).where(CleaningActivity.payload.is_not(None))
        )
    ).all()
    for activity in activities:
        photo = (activity.payload or {}).get("photo")
        if not isinstance(photo, dict) or photo.get("expired_at"):
            continue
        profile_id = photo.get("storage_profile_id")
        storage_key = photo.get("storage_key")
        if storage_key:
            referenced.add((str(profile_id or ""), str(storage_key)))
    return referenced


async def prune_orphan_direct_uploads(
    db: AsyncSession, *, now: datetime | None = None, dry_run: bool = False, limit: int = 200
) -> dict[str, object]:
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(
        hours=get_settings().direct_upload_orphan_grace_hours
    )
    referenced = await _referenced_keys(db)
    referenced_keys = {key for _, key in referenced}
    profiles = (
        await db.scalars(
            select(StorageProfile).where(StorageProfile.backend == "s3")
        )
    ).all()
    scanned = 0
    deleted = 0
    rechecked = 0
    for profile in profiles:
        if not profile.bucket:
            continue
        target = _target_from_profile(profile)
        client = build_s3_client(target)

        for prefix in ("tenants/", "v2/"):
            continuation: str | None = None
            while True:
                params = {"Bucket": profile.bucket, "Prefix": prefix}
                if continuation:
                    params["ContinuationToken"] = continuation
                page = await asyncio.to_thread(client.list_objects_v2, **params)
                for item in page.get("Contents", []):
                    key = item.get("Key")
                    modified = item.get("LastModified")
                    if not key or not modified or modified >= cutoff:
                        continue
                    if prefix == "v2/" and not is_versioned_photo_key(key):
                        continue
                    scanned += 1
                    # A v2 object can be referenced through an env-backed target
                    # or a separate profile for the same bucket. Keep it either way.
                    if (str(profile.id), key) in referenced or (prefix == "v2/" and key in referenced_keys):
                        continue
                    if not dry_run:
                        rechecked += 1
                        if rechecked > limit:
                            return {"scanned": scanned, "deleted": deleted, "dry_run": dry_run}
                        await lock_media_key(db, key)
                        if await media_key_is_referenced(db, key):
                            continue
                        try:
                            head = await asyncio.to_thread(client.head_object, Bucket=profile.bucket, Key=key)
                        except Exception as exc:
                            response = getattr(exc, "response", {}) or {}
                            if response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                                continue
                            raise
                        if head.get("LastModified") is None or head["LastModified"] >= cutoff:
                            continue
                        await asyncio.to_thread(client.delete_object, Bucket=profile.bucket, Key=key)
                    deleted += 1
                if not page.get("IsTruncated"):
                    break
                continuation = page.get("NextContinuationToken")
    return {"scanned": scanned, "deleted": deleted, "dry_run": dry_run}
