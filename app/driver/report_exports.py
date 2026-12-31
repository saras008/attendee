from html import escape
from io import BytesIO

from fastapi import Response
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle


def download(kind, fmt, period, report):
    stream = BytesIO()
    title = report["title"] + " • " + period
    summary = "   |   ".join(f"{key}: {value}" for key, value in report["totals"].items())
    table = [report["columns"], *report["rows"]]
    if fmt == "xlsx":
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        book = Workbook()
        sheet = book.active
        sheet.title = "Driver"
        sheet.freeze_panes = "A4"
        for index, row in enumerate([[title], [summary], *table], 1):
            for col, value in enumerate(row, 1):
                cell = sheet.cell(index, col)
                if isinstance(value, str):
                    cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
                    cell.data_type = "s"
                else:
                    cell.value = value
                if index <= 3:
                    cell.font = Font(bold=True, color="145457")
                if index == 3:
                    sheet.column_dimensions[get_column_letter(col)].width = 26
        book.save(stream)
    else:
        mime = "application/pdf"
        doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=24, rightMargin=24)
        styles = getSampleStyleSheet()
        small = styles["BodyText"]
        small.fontSize = 8
        grid = LongTable([[Paragraph(escape(str(v)), small) for v in row] for row in table],
                         colWidths=[(doc.width-12)/len(table[0])] * len(table[0]), repeatRows=1)
        grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                                  ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                  ("LINEBELOW", (0, 0), (-1, -1), .3, colors.lightgrey)]))
        doc.build([Paragraph(title, styles["Heading2"]), Paragraph(summary, styles["Heading3"]), grid])
    return Response(stream.getvalue(), media_type=mime, headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'attachment; filename="driver-{kind}.{fmt}"',
    })
