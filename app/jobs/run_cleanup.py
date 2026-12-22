import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.jobs.prune_audit_history import prune_old_audits
from app.jobs.prune_attendance_evidence import prune_expired_evidence
from app.jobs.prune_biometric_templates import prune_expired_templates
from app.jobs.prune_operational_photos import prune_operational_photos
from app.jobs.prune_orphan_direct_uploads import prune_orphan_direct_uploads
from app.jobs.scrub_location_evidence import scrub_old_locations


async def _run(job: str, fn: Callable[[object], Awaitable[dict[str, object]]]) -> dict[str, object]:
    try:
        async with AsyncSessionLocal() as db:
            result = await fn(db)
            await db.commit()
        status = "failed" if job == "operational_photos" and result.get("failed") else "ok"
        return {"job": job, "status": status, "result": result}
    except Exception as exc:  # one failing job must not block the others
        return {"job": job, "status": "failed", "error": type(exc).__name__}


async def run_all() -> dict[str, object]:
    jobs = [
        ("evidence", prune_expired_evidence),
        ("operational_photos", prune_operational_photos),
        ("location", scrub_old_locations),
        ("audit", prune_old_audits),
        ("biometric_templates", prune_expired_templates),
        ("direct_upload_orphans", prune_orphan_direct_uploads),
    ]
    results = []
    for name, fn in jobs:
        results.append(await _run(name, fn))
    state = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok" if all(item["status"] == "ok" for item in results) else "failed",
        "jobs": results,
    }
    path = Path(get_settings().cleanup_state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")
    return state


if __name__ == "__main__":
    final_state = asyncio.run(run_all())
    print(json.dumps(final_state))
    raise SystemExit(0 if final_state["status"] == "ok" else 1)
