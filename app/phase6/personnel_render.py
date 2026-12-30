"""File formats for a single authorized set of attendance rows."""
import csv
from collections import Counter
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, LongTable, TableStyle, Paragraph, Spacer, Image

from app.core.timezones import DEFAULT_ZONE
from app.phase6.report_detail import LEGEND
from app.phase6.reports import safe_label

IDENTITY = ["Organisasi", "NIK", "Nama", "Jabatan"]
TOTALS = ["Wajib", "Hadir", "Terlambat", "Izin", "Sakit", "Cuti", "Alpa", "Kehadiran (%)"]
DETAIL = ["Tanggal", "Lokasi", "Zona", "Shift", "Masuk", "Pulang", "Telat (mnt)", "Kerja (mnt)",
          "Lembur (mnt)", "Status"]


def status(row):
    labels = []
    if row.get("review") or row.get("approval") == "pending":
        labels.append("Perlu tinjauan")
    if row.get("check_in") and not row.get("check_out"):
        labels.append("Belum check-out")
    code = row["code"]
    value = {"-": "Tidak ada jadwal", "B": "Belum waktunya"}.get(code, LEGEND.get(code, "Perlu tinjauan"))
    return " / ".join(dict.fromkeys([value, *labels]))


def identity(p):
    return [p["organization"], p["number"], p["name"], p["position"] or "—"]


def totals(p):
    count = Counter(r["code"] for r in p["rows"])
    return [p["expected"], p["present"], p["late"], count["I"], count["S"], count["C"],
            p["absent"], p["rate"] if p["rate"] is not None else "—"]


def detail(row):
    return [row.get(k) for k in ("date", "office", "zone", "shift", "check_in", "check_out",
                                 "late", "work", "overtime")] + [status(row)]


def spreadsheet(people, period):
    book = Workbook(write_only=True)
    for name, headers, summary in [("Ringkasan", IDENTITY + ["Periode"] + TOTALS, True),
                                   ("Rincian", IDENTITY + DETAIL, False)]:
        sheet = book.create_sheet(name)
        sheet.freeze_panes = "D2"
        for i, title in enumerate(headers, 1):
            sheet.column_dimensions[get_column_letter(i)].width = 35 if title in (
                "Organisasi", "Nama", "Periode", "Status", "Lokasi") else 21

        def append(values, heading=False):
            cells = []
            for value in values:
                cell = WriteOnlyCell(sheet, value=value if not isinstance(value, str)
                                     else ILLEGAL_CHARACTERS_RE.sub("", value))
                if isinstance(value, str):
                    cell.data_type = "s"
                if heading:
                    cell.fill = PatternFill("solid", fgColor="076B64")
                    cell.font = Font(bold=True, color="FFFFFF")
                cells.append(cell)
            sheet.append(cells)

        append(headers, True)
        for p in people:
            if summary:
                append(identity(p) + [period] + totals(p))
            else:
                for row in p["rows"]:
                    append(identity(p) + detail(row))
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def pdf(p, period, signatures):
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=30, rightMargin=30, topMargin=40, bottomMargin=46)
    styles = getSampleStyleSheet()
    small = ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10)
    header = ParagraphStyle("head", parent=small, textColor=colors.white, fontName="Helvetica-Bold")
    story = []
    logo = Path(__file__).parent / "logos" / f"{p['org']}.png"
    if logo.is_file():
        story.append(Image(str(logo), 48, 48, kind="proportional", hAlign="LEFT"))
    story.extend([Paragraph("Laporan Operasional", styles["Title"]),
                  Paragraph(escape(p["organization"]), styles["Heading2"]),
                  Paragraph(escape(" · ".join(identity(p)[1:])), styles["Heading3"]),
                  Paragraph("Kehadiran · " + period + " · Waktu setempat", styles["Normal"]), Spacer(1, 14)])

    def table(headers, rows, widths):
        data = [[Paragraph(h, header) for h in headers]]
        for row in rows:
            data.append([Paragraph(escape(str(v if v is not None else "—")), small) for v in row])
        story.append(LongTable(data, colWidths=widths, repeatRows=1, style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#076B64")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#EDF5F6"), colors.white]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ])))

    table(TOTALS, [totals(p)], [64]*8)
    story.extend([Spacer(1, 16), Paragraph("Rincian per shift · durasi dalam menit", styles["Heading3"])])
    rows = []
    for r in p["rows"]:
        day, site, zone, shift, start, end, *rest = detail(r)
        rows.append([day, f"{site} ({zone})" if site else None, shift,
                     start and start.replace("T", " "), end and end.replace("T", " "), *rest])
    table(["Tanggal", "Lokasi", "Shift", "Masuk", "Pulang", "Telat", "Kerja", "Lembur", "Status"],
          rows, [50, 78, 55, 52, 52, 32, 32, 38, 123])
    if signatures:
        story.append(Paragraph("Personel ________________________ &nbsp; &nbsp; Pemeriksa ________________________",
                               ParagraphStyle("signature", spaceBefore=52, fontSize=10)))
    stamp = datetime.now(DEFAULT_ZONE).strftime("%d/%m/%Y %H:%M WIB")

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(34, 24, f"Dibuat {stamp} · {p['number']}")
        canvas.drawRightString(560, 24, f"Halaman {doc.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def render(selection, people):
    period = f"{selection.date_from} – {selection.date_to}"
    if selection.kind == "xlsx":
        return spreadsheet(people, period)
    if selection.kind == "csv":
        stream = StringIO()
        writer = csv.writer(stream)
        writer.writerow(IDENTITY + DETAIL)
        for person in people:
            for row in person["rows"]:
                writer.writerow([safe_label(v) if isinstance(v, str) else v for v in identity(person) + detail(row)])
        return stream.getvalue().encode("utf-8-sig")
    if len(people) == 1:
        return pdf(people[0], period, selection.signatures)
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        for person in people:
            archive.writestr(f"kehadiran-{person['id']}.pdf", pdf(person, period, selection.signatures))
    return out.getvalue()
