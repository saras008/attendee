"""Render a frozen edition, or a clearly marked working copy."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from textwrap import wrap

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from app.core.timezones import DEFAULT_ZONE

NAVY, TEAL, MUTED, PALE = "#142D46", "#087D76", "#516980", "#ECF4F6"


def render(data, number, history, payroll, org_id):
    out = BytesIO()
    c = Canvas(out, pagesize=A4, invariant=True)
    c.setTitle(number)
    report = data["report"]
    stats = report["summary"]
    publication = next((i for i, e in enumerate(history) if e["action"] == "publish"), None)
    if publication is not None:
        history = history[:publication+1]
    reset = max((i for i, e in enumerate(history) if e["action"] == "return"), default=-1)
    events = {e["action"]: e for e in history[reset+1:]}
    published = events.get("publish")
    status = "DITERBITKAN" if published else "DRAF"
    date = lambda s: datetime.fromisoformat(s).strftime("%d/%m/%Y")
    stamp = lambda s: datetime.fromisoformat(s).astimezone(DEFAULT_ZONE).strftime("%d/%m/%Y %H.%M WIB")
    issued = stamp(published["at"]) if published else "Belum diterbitkan"

    def label(x, y, value, size=10, color=NAVY, bold=False, width=510):
        font = "Helvetica-Bold" if bold else "Helvetica"
        value = " ".join(str(value).split())
        while size > 7 and c.stringWidth(value, font, size) > width:
            size -= 0.5
        if c.stringWidth(value, font, size) > width:
            while c.stringWidth(value + "...", font, size) > width:
                value = value[:-1]
            value += "..."
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, y, value)

    def box(x, y, w, h, fill=PALE):
        c.setFillColor(HexColor(fill))
        c.roundRect(x, y, w, h, 5, fill=1, stroke=0)

    def header():
        logo = Path(__file__).parent / "logos" / f"{org_id}.png"
        if logo.is_file():
            c.drawImage(str(logo), 40, 767, 40, 40, preserveAspectRatio=True, mask="auto")
        else:
            box(40, 767, 40, 40, TEAL)
            label(49, 781, "".join(w[0] for w in data["organization"].split()[:2]).upper(), 14, "#FFFFFF", True, 24)
        label(91, 791, data["organization"], 14, NAVY, True, 310)
        label(91, 773, number, 9, MUTED)
        label(455, 785, status, 11, TEAL if published else "#A34D0F", True)
        label(40, 731, "Rekap pendukung payroll" if payroll else "Laporan kehadiran", 23, NAVY, True)
        label(40, 709, f"{date(report['date_from'])} - {date(report['date_to'])}    /    {data['office']}", 11, TEAL, True)
        box(40, 51, 515, 1)
        label(40, 32, issued, 9, MUTED)
        label(476, 32, f"Halaman {c.getPageNumber()}", 9, MUTED)
        if not published:
            c.saveState()
            c.translate(138, 255)
            c.rotate(35)
            label(0, 0, "DRAF", 109, "#F1F4F7", True)
            c.restoreState()

    header()
    y = 680
    def line(text, size=10, bold=False):
        nonlocal y
        if y < 76:
            c.showPage()
            header()
            y = 676
        label(40, y, text, size, NAVY if bold else MUTED, bold)
        y -= 17

    for text in wrap("Klien dan layanan  /  " + (", ".join(data["clients"]) or "Tidak tercantum"), 88):
        line(text)
    if y < 450:
        c.showPage()
        header()
        y = 676
    y -= 77
    rate = stats.get("attendance_rate")
    for i, (title, value) in enumerate([
        ("Kewajiban", stats.get("expected")), ("Hadir", stats["total_present"]),
        ("Terlambat", stats["late"]), ("Kehadiran", f"{rate}%" if rate is not None else "-"),
    ]):
        x = 40 + 131 * i
        box(x, y, 122, 65)
        label(x+12, y+43, title, 9, MUTED)
        label(x+12, y+14, str(value).replace(".", ","), 18, TEAL, True)
    y -= 32
    line("Komposisi catatan", 13, True)
    for name, key in [("Tepat waktu", "present"), ("Terlambat", "late"), ("Perlu tinjauan", "pending_review")]:
        y -= 6
        box(161, y, 342, 8)
        if stats[key]:
            box(161, y, 342 * stats[key] / max(1, stats["total"]), 8, TEAL)
        label(516, y, stats[key], 9, TEAL, True)
        line(name)
    if payroll:
        total = sum(e.get("payroll") or 0 for e in report["detail"]["entries"])
        line(f"Lembur disetujui untuk rekap payroll  /  {total} menit", 10, True)
    y -= 12

    def table_head():
        nonlocal y
        box(40, y-7, 515, 24, NAVY)
        for x, text in zip((50, 194, 291, 396, 480), ("Tanggal", "Hadir", "Terlambat", "Tinjauan", "Jam kerja")):
            label(x, y, text, 9, "#FFFFFF", True)
        y -= 24

    table_head()
    for row in report["rows"]:
        if y < 80:
            c.showPage()
            header()
            y = 667
            table_head()
        m = row["metrics"]
        for x, value in zip((50, 194, 291, 396, 480), (row["label"], m["total_present"], m["late"],
                m["pending_review"], f"{m['work_minutes']//60}:{m['work_minutes']%60:02}")):
            label(x, y, value, 9)
        y -= 18
    if y < 233:
        c.showPage()
        header()
        y = 674
    y -= 12
    line("Catatan", 12, True)
    notes = data["warnings"] + data["blockers"] + [e["note"] for e in history if e.get("note")]
    for note in notes or ["Tidak ada catatan tambahan."]:
        for part in wrap(note, 89):
            line(part)
    if y < 168:
        c.showPage()
        header()
        y = 674
    y -= 14
    line("Pengesahan", 12, True)
    for key, name in (("validate", "Validasi"), ("review", "Pemeriksaan"), ("approve", "Persetujuan"), ("publish", "Penerbitan")):
        e = events.get(key)
        line(name + "   /   " + (e["name"] + "   /   " + stamp(e["at"]) if e else "Menunggu"))
    c.save()
    return out.getvalue()

