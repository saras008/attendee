"""Policy files are assembled only from authorized, organization-scoped queries."""
import csv
import io
import json
from xml.sax.saxutils import escape

from fastapi import Response
from openpyxl import Workbook
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate
from sqlalchemy import select

from app.attendance.services.policy_portal import catalog, end_date
from app.attendance.services.policy_workflow import load
from app.core.exceptions import ForbiddenError, ValidationError
from app.models.entities import AuditLog
from app.phase6.report_modes import report_permissions
from app.services.audit_service import log_audit


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def document(row):
    stream = io.BytesIO()
    styles = getSampleStyleSheet()
    lines = [
        ("Title", row.name), ("Heading2", f"{row.code} / v{row.version}"),
        ("Normal", f"Berlaku {row.effective_from} sampai {end_date(row) or 'diganti'}"),
        ("Normal", f"Lokasi {row.office_id or 'seluruh organisasi'} / Jabatan {row.position_id or 'semua'}"),
        ("Normal", row.description or ""), ("Normal", f"Alasan perubahan: {row.reason}"),
        ("Normal", f"Disahkan oleh {(row.workflow or {}).get('approved_by', '-')}"),
        ("Heading2", "Aturan versi ini"),
        ("Normal", "Aturan yang tidak tercantum mengikuti kebijakan induk."),
    ]
    lines.extend(("Normal", f"{key}: {value}") for key, value in row.rules.items())
    SimpleDocTemplate(stream).build([Paragraph(escape(text), styles[style]) for style, text in lines])
    return stream.getvalue()


async def export(db, ctx, kind, version_id, previous_id, request):
    org = ctx.organization_id
    ctx.assert_org_manage(org)
    if not report_permissions(ctx)["reports.export"]:
        raise ForbiddenError("Ekspor tidak diizinkan.")
    if kind == "audit":
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["Waktu", "Pelaku", "Tindakan", "Seri", "Sebelum", "Sesudah", "Metadata"])
        for log in await db.scalars(select(AuditLog).where(
            AuditLog.organization_id == org, AuditLog.resource_type == "attendance_policy"
        ).order_by(AuditLog.created_at.desc())):
            writer.writerow([log.created_at, log.actor_id, safe(log.action), log.resource_id,
                             json.dumps(log.before_data), json.dumps(log.after_data), json.dumps(log.metadata_json)])
        data, ext, mime = stream.getvalue().encode("utf-8-sig"), "csv", "text/csv"
    elif kind == "pdf":
        if not version_id:
            raise ValidationError("Pilih versi.")
        row = await load(db, ctx, version_id)
        if row.approval_status != "approved":
            raise ValidationError("Dokumen resmi hanya tersedia untuk versi yang disahkan.")
        data, ext, mime = document(row), "pdf", "application/pdf"
    else:
        book = Workbook()
        sheet = book.active
        if kind == "comparison":
            if not version_id or not previous_id or version_id == previous_id:
                raise ValidationError("Pilih dua versi.")
            a, b = await load(db, ctx, previous_id), await load(db, ctx, version_id)
            if a.series_id != b.series_id:
                raise ValidationError("Seri kebijakan berbeda.")
            sheet.append(["Aturan", f"{a.code} v{a.version}", f"{b.code} v{b.version}"])
            for key in sorted(a.rules.keys() | b.rules.keys()):
                sheet.append([key, safe(a.rules.get(key, "Induk")), safe(b.rules.get(key, "Induk"))])
        else:
            sheet.append(["Kode", "Nama", "Versi", "Lokasi", "Jabatan", "Mulai", "Akhir", "Status", "Persetujuan"])
            result = await catalog(db, ctx, org)
            names = {str(v["id"]): v["name"] for v in result["offices"] + result["positions"]}
            for v in result["items"]:
                if not v["historical"]:
                    sheet.append([safe(v["code"]), safe(v["name"]), v["version"],
                                  safe(names.get(v["office_id"], "Organisasi")), safe(names.get(v["position_id"], "Semua")),
                                  v["effective_from"], v["last_day"], v["state"], v["approval_status"]])
        sheet.freeze_panes = "A2"
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = 28
        stream = io.BytesIO()
        book.save(stream)
        data, ext, mime = stream.getvalue(), "xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    entry = await log_audit(db, ctx, action="attendance_policy.exported", resource_type="attendance_policy",
                            after={"kind": kind, "version": str(version_id), "previous": str(previous_id)}, request=request)
    entry.metadata_json = {"roles": sorted(ctx.roles)}
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="kebijakan-{kind}.{ext}"', "Cache-Control": "no-store"})
