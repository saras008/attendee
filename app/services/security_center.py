"""Redacted account and organization security timeline."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.entities import AuditLog, DeviceNotice, PersonalBinding, SecurityProfile
from app.permissions.context import HR_ADMIN
from app.services.audit_service import log_audit

EVENTS = {
    "security.export_denied": "Ekspor ditolak",
    "security.review_pending": "Persetujuan diminta",
    "security.review_approved": "Tindakan disetujui",
    "security.review_rejected": "Tindakan ditolak",
    "security.review_invalidated": "Persetujuan tidak berlaku",
    "security.review_consumed": "Persetujuan digunakan",
    "web.proof_rejected": "Verifikasi ditolak",
    "device.invalid_signature": "Tanda tangan perangkat tidak valid",
    "device.suspended": "Perangkat ditangguhkan",
    "device.revoked": "Akses perangkat dicabut",
    "device.active": "Perangkat diaktifkan",
    "device.notice.lost": "Perangkat dilaporkan hilang",
    "web.recovery": "Pemulihan akun",
    "web.passkey_login": "Masuk dengan passkey",
    "web.totp_login": "Masuk dengan Authenticator",
    "web.passkey_linked": "Passkey ditautkan",
    "web.monitor_started": "Mode monitor diaktifkan",
    "web.session_revoked": "Sesi dicabut",
    "web.logout_all": "Keluar dari semua perangkat",
    "web.browser_removed": "Peramban dihapus",
    "web.trusted": "Peramban dipercaya",
    "security.mfa_issue": "Pendaftaran faktor kedua dimulai",
    "security.mfa_reissue": "Pendaftaran faktor kedua diterbitkan ulang",
    "security.mfa_reset": "Faktor kedua diatur ulang",
    "admin.user_roles_changed": "Peran akun diubah",
    "account.roles_changed": "Hak akses diubah",
    "account.role_added": "Peran ditambahkan",
    "account.role_removed": "Peran dicabut",
    "admin.user_password_reset": "Kata sandi diatur ulang",
}
WARNINGS = {"security.export_denied", "web.proof_rejected", "device.invalid_signature", "device.notice.lost",
            "web.recovery", "security.mfa_reset", "admin.user_password_reset"}


async def security_center(db, ctx, current, organization):
    uid, org = ctx.user.id, ctx.user.organization_id
    admin = ctx.is_super_admin or any(
        g.name == HR_ADMIN and g.organization_id == org and g.office_id is None for g in ctx.grants
    )
    if organization and not admin:
        raise HTTPException(403, "organization_security_required")
    now = datetime.now(timezone.utc)
    query = select(AuditLog.id, AuditLog.action, AuditLog.resource_type, AuditLog.resource_id,
                   AuditLog.created_at).where(
        AuditLog.organization_id == org, AuditLog.action.in_(EVENTS),
        AuditLog.created_at.between(now - timedelta(days=30), now),
    )
    if not organization:
        query = query.where((AuditLog.actor_id == uid) | (
            AuditLog.resource_type.in_(("user", "user_account")) & (AuditLog.resource_id == uid)
        ))
    rows = await db.execute(query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(30))
    events, groups = [], {}
    for row in rows:
        # Correlate within the authorized result only. Never expose raw resource or session IDs.
        group = groups.setdefault((row.resource_type, row.resource_id or row.id), row.id)
        events.append(dict(id=row.id, related=group, at=row.created_at, label=EVENTS[row.action],
                           warning=row.action in WARNINGS))
    recovery = await db.scalar(select(func.json_array_length(SecurityProfile.recovery_hashes)).where(
        SecurityProfile.organization_id == org, SecurityProfile.user_id == uid,
        func.json_typeof(SecurityProfile.recovery_hashes) == "array"))
    devices = await db.scalar(select(func.count()).select_from(PersonalBinding).where(
        PersonalBinding.organization_id == org, PersonalBinding.user_id == uid, PersonalBinding.state == "active"))
    pending = await db.scalar(select(func.count()).select_from(DeviceNotice).where(
        DeviceNotice.organization_id == org, DeviceNotice.user_id == uid, DeviceNotice.delivered_at.is_(None)))
    if organization:
        await log_audit(db, ctx, action="security.timeline_read", resource_type="organization", resource_id=org)
    result = dict(organization_id=org, can_review=admin, roles=sorted(ctx.roles), method=current.mfa_method,
                  active_devices=devices, pending_notices=pending, recovery_available=bool(recovery), events=events)
    if organization:
        await db.commit()
    return result
