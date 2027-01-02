"""XLSX renderer. Only receives data already filtered by report permissions."""
from datetime import date, datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from app.phase6.reports import CSV_METRIC_COLUMNS

LABELS = dict(zip(CSV_METRIC_COLUMNS, [
    "Catatan", "Tepat waktu", "Terlambat", "Perlu tinjauan", "Ditolak", "Disetujui",
    "Pulang awal", "Entri lembur", "Kerja (menit)", "Lembur (menit)", "Terlambat (menit)",
    "Rata-rata terlambat (menit)", "Total hadir",
]))
LABELS.update(expected="Kewajiban hadir", absent="Alpa", on_leave="Izin, sakit, cuti",
              attendance_rate="Tingkat kehadiran (%)", punctuality_rate="Ketepatan waktu (%)")


def render(payload, filters):
    book = Workbook(write_only=True)
    title = PatternFill("solid", fgColor="153455")
    heading = PatternFill("solid", fgColor="076B64")
    white = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    period = f"{payload['date_from']} – {payload['date_to']}"

    def sheet(name, headers, rows, freeze="B4"):
        ws = book.create_sheet(name)
        ws.freeze_panes = freeze
        ws.sheet_view.showGridLines = False
        for i, header in enumerate(headers, 1):
            ws.column_dimensions[get_column_letter(i)].width = (
                12 if isinstance(header, date) else max(22, min(46, len(header) + 8))
            )

        ws.row_dimensions[1].height = 34
        ws.row_dimensions[3].height = 30
        if name in {"Ringkasan", "Definisi KPI"}:
            ws.column_dimensions["A"].width = 38
            ws.column_dimensions["B"].width = 66
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = "1:3"

        def write(values, style=None):
            cells = []
            for value in values:
                if isinstance(value, str):
                    value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32767]
                cell = WriteOnlyCell(ws, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"  # includes user-provided names beginning with '='
                elif isinstance(value, datetime):
                    cell.number_format = "dd/mm/yyyy hh:mm"
                elif isinstance(value, date):
                    cell.number_format = "dd/mm" if style else "dd/mm/yyyy"
                if style:
                    cell.fill, cell.font = style, white
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cells.append(cell)
            ws.append(cells)

        write([name, period] + [""] * (len(headers)-2), title)
        write(["Dibuat (UTC)", payload["generated_at"].replace(tzinfo=None)])
        write(headers, heading)
        count = 3
        for row in rows:
            if name == "Definisi KPI":
                ws.row_dimensions[count + 1].height = 42
            write(row)
            count += 1
        ws.auto_filter.ref = f"A3:{get_column_letter(len(headers))}{count}"

    summary = payload["summary"]
    detail = payload.get("detail")
    extra = []
    if detail:
        extra = [("Personel terlambat", detail["late_people"]), ("Terlambat berulang", detail["repeated"])]
    sheet("Ringkasan", ["Indikator / Filter", "Nilai"], [
        *((LABELS.get(key, key), value) for key, value in summary.items()),
        *extra,
        *((key, str(value)) for key, value in filters.items() if value is not None),
    ])
    keys = [key for key in CSV_METRIC_COLUMNS if key in summary]
    sheet("Agregat", ["Kelompok", *(LABELS[k] for k in keys)],
          ([row["label"], *(row["metrics"][k] for k in keys)] for row in payload["rows"]))
    definitions = [(LABELS.get(k, k), v) for k, v in payload["metric_definitions"].items()]
    if detail:
        people = {p["id"]: p for p in detail["people"]}
        entries = detail["entries"]
        days = detail["days"]
        sheet("Rekap Personel", ["NIK", "Nama personel", "Organisasi", "Divisi", "Jabatan", "Layanan",
              "Wajib", "Penugasan hadir", "Hari hadir", "Kerja (menit)", "Terlambat", "Pulang awal", "Izin, sakit, cuti", "Alpa", "Kehadiran (%)"],
              ([p.get(k) for k in ("number", "name", "organization", "division", "position", "service",
                "expected", "present", "worked_days", "work_minutes", "late", "early", "leave", "absent", "rate")] for p in people.values()), "C4")
        sheet("Matriks Kehadiran", ["NIK", "Nama personel", *(date.fromisoformat(d) for d in days)],
              ([p["number"], p["name"], *(" / ".join(entries[i]["code"] for i in p["cells"].get(d, []))
                or "—" for d in days)] for p in people.values()), "C4")
        headers = ["NIK", "Nama personel", "Tanggal", "Lokasi", "Shift", "Zona waktu", "Mulai", "Selesai",
                   "Masuk", "Pulang", "Status", "Persetujuan", "Kerja (menit)", "Telat (menit)",
                   "Pulang awal (menit)", "Lembur sesuai kebijakan (menit)", "Tambahan aktual", "Diajukan", "Disetujui",
                   "Keputusan", "Pemberi keputusan", "Rekap payroll", "ID penugasan", "Perlu tinjauan"]

        def lines(predicate):
            for e in entries:
                if predicate(e):
                    p = people[e["person"]]
                    yield [p["number"], p["name"], date.fromisoformat(e["date"]), e["office"], e["shift"],
                           e["zone"], *(datetime.fromisoformat(e[k]) if e[k] else None
                           for k in ("start", "end", "check_in", "check_out")), detail["legend"][e["code"]],
                           e["approval"], e["work"], e["late"], e["early"], e["overtime"], e.get("extra"), e.get("requested"),
                           e.get("approved"), e.get("decision"), e.get("approver"), e.get("payroll"),
                           e.get("assignment_id"), "Ya" if e.get("review") else ""]

        sheet("Detail Kehadiran", headers, lines(lambda e: True), "C4")
        sheet("Keterlambatan", headers, lines(lambda e: e["code"] == "T" or e["early"]), "C4")
        sheet("Lembur", headers, lines(lambda e: e["overtime"] or e.get("extra") or e.get("decision")), "C4")
        sheet("Izin dan Ketidakhadiran", headers, lines(lambda e: e["code"] in ("I", "S", "C", "A")), "C4")
        definitions.extend(detail["legend"].items())
    sheet("Definisi KPI", ["Indikator / Kode", "Keterangan dan definisi metrik laporan"], definitions)
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()

