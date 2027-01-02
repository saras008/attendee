"""Read-only mobile monitoring. Never infer local queue depth from issued grants."""

import asyncio
import re
from collections import Counter
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, func, select

from app.attendance.services.sync_queue import LATE, grant_rows
from app.models.entities import AttendanceEvent as Event
from app.models.entities import AttendanceException as Case
from app.models.entities import AttendanceRecord as Record
from app.models.entities import AttendanceSyncBatch as Batch
from app.models.entities import InstallationKey as Key
from app.models.entities import Office
from app.models.entities import PersonalBinding as Binding


async def devices(db, org, now):
    rows = await db.execute(
        select(Key.app_version, func.count(), func.max(Key.last_seen_at))
        .join(
            Binding, and_(Binding.organization_id == Key.organization_id, Binding.key_id == Key.id)
        )
        .where(
            Key.organization_id == org,
            Binding.state == "active",
            Binding.ended_at.is_(None),
            Key.purpose == "personal",
            Key.last_seen_at.between(now - timedelta(hours=24), now),
        )
        .group_by(Key.app_version)
    )
    versions = Counter()
    latest = None
    for version, count, seen in rows:
        # Versions are client metadata. Do not echo arbitrary text or group by device.
        label = (
            version
            if re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}(?:\+\d{1,10})?", version or "", re.ASCII)
            else "unknown"
        )
        versions[label] += count
        latest = max(latest, seen) if latest else seen
    snapshot, sites = await scoped_pilot(db, org, now)
    diagnostics = crash_sample(snapshot, sites, now)
    return {
        "active": sum(versions.values()),
        "versions": dict(versions.most_common()),
        "reported_at": latest,
        "crash_free_percent": snapshot["overall"]["crash_free"]["percent"] if diagnostics else None,
        "diagnostics": diagnostics,
    }


async def attendance(db, org, now):
    status = Event.metadata_json["attendance_status"].as_string()
    rows = await db.execute(
        select(
            Office.name,
            func.count(),
            func.count().filter(status.in_(("present", "late"))),
            func.count().filter(status == "pending_review"),
            func.count().filter(status == "rejected"),
            func.max(Event.server_received_at),
        )
        .select_from(Event)
        .outerjoin(
            Record,
            and_(
                Record.id == Event.attendance_record_id,
                Record.organization_id == org,
                Record.employee_id == Event.employee_id,
            ),
        )
        .outerjoin(
            Office,
            and_(
                Office.id == Record.office_id,
                Office.organization_id == org,
                Office.deleted_at.is_(None),
            ),
        )
        .where(
            Event.organization_id == org,
            Event.server_received_at.between(now - timedelta(hours=24), now),
            Event.event_type.in_(("check_in", "check_out")),
            Event.source.in_(("online", "offline")),
        )
        .group_by(Office.id, Office.name)
        .order_by(Office.name, Office.id)
    )
    sites = []
    total = accepted = unknown = 0
    latest = None
    for name, count, success, review, rejected, seen in rows:
        total += count
        accepted += success
        unknown += count - success - review - rejected
        latest = max(latest, seen) if latest else seen
        if review or rejected:
            sites.append({"site": name, "review": review, "rejected": rejected})
    return {
        "total": total,
        "accepted": accepted,
        "unclassified": unknown,
        "sites": sites,
        "reported_at": latest,
        "success_percent": round(100 * accepted / total, 2) if total and not unknown else None,
    }


async def sync(db, org, now):
    failed, partial, received = (
        await db.execute(
            select(
                func.count().filter(Batch.processing_status == "failed"),
                func.count().filter(Batch.processing_status == "partial"),
                func.max(Batch.received_at),
            ).where(
                Batch.organization_id == org,
                Batch.received_at.between(now - timedelta(hours=24), now),
            )
        )
    ).one()
    # Only signed submissions actually reported to the server are counted.
    pending, oldest, recent = (
        await db.execute(
            grant_rows(org)
            .where(Case.code == LATE, Case.created_at <= now)
            .with_only_columns(
                func.count(Case.id), func.min(Case.created_at), func.max(Case.created_at)
            )
        )
    ).one()
    return {
        "failed": failed,
        "partial": partial,
        "manual_pending": pending,
        "oldest_at": oldest,
        "local_queue": None,
        "reported_at": max(filter(None, (received, recent)), default=None),
    }


ALERTS = {
    "technical_failures": "Kegagalan teknis lebih dari 5% dalam 10 menit",
    "attendance_down": "Layanan absensi tidak tersedia",
    "tenant_access": "Indikasi akses lintas organisasi",
    "evidence_lost": "Kehilangan bukti terkonfirmasi",
    "recovery_mismatch": "Bukti pemulihan tidak cocok",
    "duplicate_transaction": "Transaksi ganda",
    "queue_age": "Antrean melebihi satu jam",
    "storage": "Penyimpanan server di atas 80%",
    "certificate": "Sertifikat segera kedaluwarsa",
    "old_version": "Versi lama",
}


def pilot_snapshot(org, now):
    import os
    from pathlib import Path

    from app.services.pilot_feed import read_feed
    from app.services.pilot_metrics import Export, evaluate

    root = os.getenv("MOBILE_PILOT_EXPORT_DIR")
    if not root:
        return None
    try:
        data = read_feed(Path(root) / f"{org}.json", Export)
        if not data.cohorts or not now - timedelta(minutes=5) <= data.end <= now:
            return None
        return evaluate(data, organization=org)
    except (OSError, ValueError, RecursionError):
        return None


async def scoped_pilot(db, org, now):
    snapshot = await asyncio.to_thread(pilot_snapshot, org, now)
    if not snapshot:
        return None, {}
    rows = await db.execute(
        select(Office.id, Office.name).where(
            Office.organization_id == org,
            Office.id.in_([UUID(site) for site in snapshot["by_site"]]),
            Office.deleted_at.is_(None),
        )
    )
    return snapshot, {str(site): name for site, name in rows}


def crash_sample(snapshot, sites, now):
    if not snapshot or snapshot["by_site"].keys() != sites.keys():
        return None
    # Do not report a clean aggregate if a whole cohort went silent.
    oldest = snapshot["end"]
    for cohort in snapshot["cohorts"]:
        last = cohort["reported"].get("diagnostics")
        if not cohort["coverage"]["count"] or not last or last < now - timedelta(minutes=5):
            return None
        oldest = min(oldest, last)
    coverage = snapshot["overall"]["coverage"]
    return {
        "start": snapshot["start"],
        "end": snapshot["end"],
        "reported_at": oldest,
        "measured": coverage["count"],
        "sessions": coverage["total"],
    }


async def incidents(db, org, now):
    from datetime import datetime

    from app.models.entities import Employee, EmployeeOffice

    site = (
        select(Office.name)
        .join(EmployeeOffice, EmployeeOffice.office_id == Office.id)
        .where(
            EmployeeOffice.organization_id == org,
            Office.organization_id == org,
            EmployeeOffice.employee_id == Employee.id,
            EmployeeOffice.is_primary,
            Office.deleted_at.is_(None),
        )
        .order_by(Office.id)
        .limit(1)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(Binding.queue_report, Employee.service_line, site)
        .join(Employee, Employee.id == Binding.employee_id)
        .where(
            Employee.organization_id == org,
            Binding.organization_id == org,
            Binding.state == "active",
            Binding.ended_at.is_(None),
            Binding.queue_report.is_not(None),
        )
    )
    groups = {}
    latest = None
    for report, service, name in rows:
        if not report:
            continue
        contact = datetime.fromisoformat(report["contact"])
        if not report["pending"] and (
            not report.get("retry_id") or contact < now - timedelta(hours=24)
        ):
            continue
        group = groups.setdefault(
            (service, name), {"service": service, "site": name, "queues": [], "alerts": []}
        )
        group["queues"].append(report)
        latest = max(latest, contact) if latest else contact
    for group in groups.values():
        delayed = any(
            r["oldest_at"] and datetime.fromisoformat(r["oldest_at"]) < now - timedelta(hours=1)
            for r in group["queues"]
        )
        if delayed:
            group["alerts"] = [{"severity": 2, "title": ALERTS["queue_age"]}]
    snapshot, sites = await scoped_pilot(db, org, now)
    available = False
    if snapshot:
        available = (
            snapshot["by_site"].keys() == sites.keys()
            and not snapshot["overall"]["stale_sources"]
            and all(
                now - at <= timedelta(seconds=30 if source == "critical" else 300)
                for cohort in snapshot["cohorts"]
                for source, at in cohort["reported"].items()
            )
        )
        latest = max(snapshot["end"], latest) if latest else snapshot["end"]
        site_reasons = set()
        for site_id, report in snapshot["by_site"].items():
            if not report["alerts"]:
                continue
            name = sites.get(site_id)
            if name is None:
                available = False
                continue
            site_reasons.update(alert["reason"] for alert in report["alerts"])
            groups[("pilot", site_id)] = {
                "site": name,
                "service": "Absensi",
                "queues": [],
                "alerts": [
                    {
                        "severity": {"critical": 1, "high": 2, "info": 4}[a["priority"]],
                        "title": ALERTS[a["reason"]],
                    }
                    for a in report["alerts"]
                ],
            }
        # Two offices each reporting 1/10 exceed the 5% threshold together.
        # Never disclose an aggregate containing a site outside the verified scope.
        if snapshot["by_site"].keys() == sites.keys():
            unmatched = [
                {"severity": 1, "title": ALERTS[alert["reason"]]}
                for alert in snapshot["overall"]["alerts"]
                if alert["priority"] == "critical" and alert["reason"] not in site_reasons
            ]
            if unmatched:
                groups[("pilot", "all")] = {
                    "site": "Lintas lokasi",
                    "service": "Absensi",
                    "queues": [],
                    "alerts": unmatched,
                }
    return {"groups": list(groups.values()), "reported_at": latest, "pilot_available": available}
