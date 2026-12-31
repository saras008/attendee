"""Render bounded groups and independently readable encrypted archives."""

import base64
import secrets
import string
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pyzipper
from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

LIMIT = 250_000_000


def groups(rows, size):
    by_line = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_line[r["line"]][r["person"]].append(r)
    for line, people in by_line.items():
        values = list(people.values())
        for i in range(0, len(values), size):
            yield line, [row for person in values[i : i + size] for row in person]


def pages(rows):
    weeks = defaultdict(list)
    for r in rows:
        d = date.fromisoformat(r["day"])
        weeks[r["person"], d - timedelta(days=d.weekday())].append(r)
    for (_, week), duties in weeks.items():
        for i in range(0, len(duties), 7):
            yield week, duties[i : i + 7]


def status(value):
    return {
        "present": "Hadir",
        "on_time": "Tepat waktu",
        "late": "Terlambat",
        "absent": "Alpa",
        "missed": "Tidak hadir",
        "pending_review": "Perlu tinjauan",
        "assigned": "Terjadwal",
        "checked_in": "Sudah masuk",
        "checked_out": "Sudah pulang",
        "completed": "Selesai",
        "early_leave": "Pulang awal",
        "leave": "Izin",
    }.get(value, value.replace("_", " ").title())


def pdf(path, meta, rows, images, number, qr, logo, summary=False):
    c = Canvas(str(path), pagesize=A4, pageCompression=1)

    def label(x, y, value, size=10, width=500, bold=False):
        font = "Helvetica-Bold" if bold else "Helvetica"
        value = str(value)
        c.setFont(font, min(size, width * size / max(1, c.stringWidth(value, font, size))))
        c.drawString(x, y, value)

    references = ", ".join(sorted({meta["refs"][r["contract"]] for r in rows}))

    def header():
        c.setFillColorRGB(0.06, 0.2, 0.31)
        if logo:
            c.drawImage(
                ImageReader(BytesIO(base64.b64decode(logo))),
                32,
                769,
                44,
                44,
                preserveAspectRatio=True,
                mask="auto",
            )
        label(85, 801, meta["org"], 15, 475, True)
        label(85, 784, meta["address"], 9, 470)
        label(
            32,
            754,
            f"{meta['client']}  /  {meta['site']}  /  {meta['line'].upper()}",
            13,
            530,
            True,
        )
        label(
            32,
            737,
            f"{meta['start']} - {meta['end']}   |   Kontrak " + references,
            9,
            530,
        )
        c.line(32, 728, 563, 728)

    def finish():
        label(
            32,
            29,
            f"{number}  |  Revisi {meta['revision']}  |  {meta['created']}  |  Hal. {c.getPageNumber()}",
            8,
            530,
        )
        if not meta["final"]:
            c.saveState()
            c.translate(295, 420)
            c.rotate(40)
            c.setFillColorRGB(0.65, 0.1, 0.1, alpha=0.35)
            c.setFont("Helvetica-Bold", 30)
            c.drawCentredString(0, 0, "DRAFT — BELUM DISAHKAN")
            c.setFont("Helvetica", 20)
            c.drawCentredString(0, -28, "Tidak untuk penagihan")
            c.restoreState()
        c.showPage()

    header()
    label(
        32, 684, "Ringkasan kehadiran  /  " + ("FINAL" if meta["final"] else "DRAFT"), 18, bold=True
    )
    complete = sum(all(p in images for p in r["photos"]) for r in rows)
    counts = {
        "Personel unik": len({r["person"] for r in rows}),
        "Penugasan": len(rows),
        "Bukti lengkap": complete,
        "Bukti tidak lengkap": len(rows) - complete,
    }
    counts.update(Counter(status(r["status"]) for r in rows))
    for i, (k, v) in enumerate(counts.items()):
        label(34, 646 - 19 * i, k)
        label(290, 646 - 19 * i, v, bold=True)
    if qr:
        createBarcodeDrawing("QR", value=qr, width=105, height=105).drawOn(c, 440, 529)
        label(443, 520, "Verifikasi status dokumen", 8)
    if meta.get("copy"):
        label(32, 305, "Salinan ulang", 12, bold=True)
    if complete < len(rows):
        label(32, 283, "Bukti foto tidak lengkap", 12, bold=True)
    for i, s in enumerate(["Dibuat oleh", "Diperiksa oleh", "Diketahui oleh Klien"]):
        x = 32 + 180 * i
        label(x, 221, s)
        c.line(x, 130, x + 145, 130)
    finish()
    if not summary:
        for week, batch in pages(rows):
            header()
            label(32, 703, batch[0]["name"], 13, 290, True)
            label(
                334,
                703,
                f"{max(str(week), meta['start'])} - {min(str(week + timedelta(days=6)), meta['end'])}",
                10,
            )
            for i, r in enumerate(batch):
                y = 607 - i * 91
                c.setStrokeColorRGB(0.8, 0.85, 0.9)
                c.line(32, y, 563, y)
                label(32, y + 51, r["day"], 11, bold=True)
                label(32, y + 32, status(r["status"]), 9, 132)
                for j, key in enumerate(r["photos"]):
                    x = 170 + j * 198
                    t = r["times"][j]
                    label(x, y + 53, ["Masuk", "Pulang"][j], 9, bold=True)
                    label(
                        x,
                        y + 34,
                        datetime.fromisoformat(t)
                        .astimezone(ZoneInfo(meta["zone"]))
                        .strftime("%d/%m %H:%M")
                        if t
                        else "-",
                        9,
                    )
                    if key in images:
                        c.drawImage(
                            str(images[key]), x + 66, y + 4, 123, 81, preserveAspectRatio=True
                        )
                    else:
                        label(x + 65, y + 40, ("Gagal dimuat" if key else r["missing"][j]), 9, 118)
            finish()
    c.save()


def archive(files, out, limit=LIMIT):
    password = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16))
    with pyzipper.AESZipFile(
        out, "w", compression=pyzipper.ZIP_STORED, encryption=pyzipper.WZ_AES
    ) as z:
        z.setpassword(password.encode())
        z.setencryption(pyzipper.WZ_AES, nbits=256)
        for f in files:
            z.write(f, f.name)
    if Path(out).stat().st_size > limit:
        raise ValueError("ZIP melebihi batas")
    return password


def packages(files, limit=LIMIT):
    batch = []
    size = 0
    for f in files:
        cost = f.stat().st_size + 1024
        if cost > limit:
            raise ValueError("PDF melebihi batas")
        if size + cost > limit:
            yield batch
            batch = []
            size = 0
        batch.append(f)
        size += cost
    if batch:
        yield batch
