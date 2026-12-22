"""Expire configured Cleaning, patrol, and issue photos, leaving their audit records."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.models.entities import CleaningActivity, PatrolScan
from app.services.audit_service import log_audit
from app.services.media_references import lock_media_key, media_key_is_referenced
from app.services.media_retention import operational_photo_policies
from app.services.storage_profile_service import build_s3_client, get_target_for_profile_id

logger = logging.getLogger(__name__)


async def _delete_photo(db, *, backend, profile_id, key):
    if backend == "local":
        root = Path(get_settings().attendance_evidence_local_dir).resolve()
        path = (root / key).resolve()
        if not path.is_relative_to(root) or path == root:
            raise ValueError("Invalid local evidence path")
        await asyncio.to_thread(path.unlink, missing_ok=True)
    elif backend == "s3":
        target = await get_target_for_profile_id(db, UUID(str(profile_id)) if profile_id else None)
        if target.backend != "s3" or not target.bucket:
            raise ValueError("Missing S3 storage target")
        await asyncio.to_thread(build_s3_client(target).delete_object, Bucket=target.bucket, Key=key)
    else:
        raise ValueError("Unknown evidence storage backend")


async def prune_operational_photos(db, *, now=None, dry_run=False, limit=100):
    now = now or datetime.now(timezone.utc)
    policies = operational_photo_policies()
    results = {}
    for category, days in policies.items():
        if days is None:
            results[category] = {"enabled": False}
            continue
        cutoff = now - timedelta(days=days)
        if category == "patrol":
            query = select(PatrolScan).where(
                PatrolScan.scanned_at <= cutoff, PatrolScan.photo_storage_key.is_not(None),
                PatrolScan.photo_expired_at.is_(None),
            ).order_by(PatrolScan.scanned_at, PatrolScan.id)
        else:
            type_filter = (CleaningActivity.activity_type == "issue" if category == "issue"
                           else CleaningActivity.activity_type.in_(("photo", "checklist")))
            query = select(CleaningActivity).where(
                type_filter, CleaningActivity.created_at <= cutoff,
                CleaningActivity.payload["photo"]["storage_key"].as_string().is_not(None),
                CleaningActivity.payload["photo"]["expired_at"].as_string().is_(None),
            ).order_by(CleaningActivity.created_at, CleaningActivity.id)
        query = query.limit(limit)
        if not dry_run:
            query = query.with_for_update(skip_locked=True)
        rows = (await db.scalars(query)).all()
        count_label = "would_delete" if dry_run else "deleted"
        counts = {"enabled": True, "scanned": len(rows), count_label: 0, "shared": 0, "failed": 0}
        for row in rows:
            activity = row if category != "patrol" else None
            if activity is not None:
                photo = activity.payload["photo"]
                key, backend, profile_id = photo["storage_key"], photo.get("backend"), photo.get("storage_profile_id")
            else:
                key, backend, profile_id = row.photo_storage_key, row.photo_storage_backend, row.photo_storage_profile_id
            try:
                if not dry_run:
                    await lock_media_key(db, key)
                shared = await media_key_is_referenced(
                    db, key, exclude_activity_id=row.id if activity is not None else None,
                    exclude_scan_id=row.id if activity is None else None,
                )
                if shared:
                    counts["shared"] += 1
                elif not dry_run:
                    await _delete_photo(db, backend=backend, profile_id=profile_id, key=key)
                if not dry_run:
                    if activity is not None:
                        # Expired entries keep their storage key for audit. The
                        # presence of expired_at prevents future reads.
                        activity.payload = {**activity.payload, "photo": {**photo, "expired_at": now.isoformat()}}
                    else:
                        row.photo_expired_at = now
                    await log_audit(db, None, action="media.photo_expired",
                                    resource_type="cleaning_activity" if activity is not None else "patrol_scan",
                                    resource_id=row.id, organization_id=row.organization_id,
                                    after={"category": category, "storage_backend": backend, "deleted": not shared})
                counts[count_label] += int(not shared)
            except Exception:
                counts["failed"] += 1
                logger.exception("Operational photo retention failed", extra={"category": category, "record_id": str(row.id)})
        results[category] = counts
    await db.flush()
    return {"dry_run": dry_run, "categories": results, "failed": sum(row.get("failed", 0) for row in results.values())}

async def preview() -> None:
    import json

    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        print(json.dumps(await prune_operational_photos(db, dry_run=True)))


if __name__ == "__main__":
    asyncio.run(preview())
