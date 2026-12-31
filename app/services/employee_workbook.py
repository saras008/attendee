"""Read the single data sheet into the existing bounded CSV validation pipeline."""

import csv
import io
from datetime import datetime
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.core.exceptions import ValidationError
from app.services.employee_import_service import HEADERS


def template():
    book = Workbook()
    sheet = book.active
    sheet.title = "Karyawan"
    sheet.freeze_panes = "C2"
    sheet.append(HEADERS)
    for index, cell in enumerate(sheet[1], 1):
        cell.fill = PatternFill("solid", fgColor="164E63")
        cell.font = Font(bold=True, color="FFFFFF")
        column = sheet.column_dimensions[get_column_letter(index)]
        column.width = 30 if cell.value in ("full_name", "email") else 23
        column.number_format = (
            "@" if cell.value not in ("date_of_birth", "hire_date") else "yyyy-mm-dd"
        )
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def convert(content, limit, max_bytes):
    data = io.BytesIO(content)
    try:
        with ZipFile(data) as archive:
            files = archive.infolist()
            if len(files) > 200 or sum(f.file_size for f in files) > min(
                32 * 1024 * 1024, max_bytes * 12
            ):
                raise ValidationError("Ukuran isi Excel melampaui batas")
            for info in files:
                if info.filename.lower().endswith(".bin"):
                    raise ValidationError("Gunakan berkas tanpa makro")
                if info.filename.lower().endswith((".xml", ".rels")):
                    xml = archive.read(info).replace(b"\0", b"").upper()
                    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
                        raise ValidationError("Struktur XML tidak didukung")
        book = load_workbook(data, read_only=True, keep_links=False, data_only=False)
        try:
            if len(book.worksheets) != 1:
                raise ValidationError("Gunakan satu lembar karyawan")
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            output = io.StringIO()
            writer = csv.writer(output)
            for index, row in enumerate(sheet.rows, 1):
                if index > limit + 1 or len(row) > len(HEADERS):
                    raise ValidationError("Jumlah kolom atau baris Excel melampaui batas")
                if any(cell.data_type in ("f", "e") for cell in row):
                    raise ValidationError(
                        f"Baris {index} mengandung rumus atau galat. Tempel sebagai nilai."
                    )
                values = [
                    v.date().isoformat() if isinstance(v, datetime) else v
                    for v in (cell.value for cell in row)
                ]
                writer.writerow(values if any(v is not None for v in values) else [])
                if output.tell() > max_bytes:
                    raise ValidationError("Ukuran data Excel melampaui batas")
            return output.getvalue().encode("utf-8")
        finally:
            book.close()
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError("Berkas Excel tidak dapat dibaca. Gunakan template XLSX.") from exc
