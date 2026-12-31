import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from fastapi import Request
from pydantic import EmailStr, TypeAdapter
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.entities import Department, Employee, EmployeeOffice, Office, Organization, Position
from app.permissions.context import TenantContext
from app.schemas.employee_import import ImportErrorItem, ImportPreviewItem, ImportResult
from app.services.audit_service import log_audit

LEGACY_HEADERS = [
    "employee_number",
    "full_name",
    "email",
    "phone",
    "gender",
    "date_of_birth",
    "hire_date",
    "employment_type",
    "employment_status",
    "department_code",
    "position_code",
    "office_codes",
]
HEADERS = [*LEGACY_HEADERS, "service_line"]

email_adapter = TypeAdapter(EmailStr)


def template_csv() -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(HEADERS)
    return output.getvalue()


@dataclass
class _ParsedRow:
    number: int
    values: dict
    errors: list[ImportErrorItem] = field(default_factory=list)


def _parse_date(value: str, field_name: str, row: _ParsedRow) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        row.errors.append(
            ImportErrorItem(
                row=row.number, field=field_name, message="invalid ISO date", value=value
            )
        )
        return None


def _parse_email(value: str, field_name: str, row: _ParsedRow) -> str | None:
    if not value:
        return None
    try:
        return str(email_adapter.validate_python(value)).lower()
    except PydanticValidationError:
        row.errors.append(
            ImportErrorItem(row=row.number, field=field_name, message="invalid email", value=value)
        )
        return None


async def _load_lookups(db: AsyncSession, organization_id: UUID) -> tuple[dict, dict, dict]:
    departments = {
        row.code: row.id
        for row in (
            await db.scalars(
                select(Department).where(
                    Department.organization_id == organization_id,
                    Department.status == "active",
                    Department.deleted_at.is_(None),
                )
            )
        ).all()
    }
    positions = {
        row.code: row.id
        for row in (
            await db.scalars(
                select(Position).where(
                    Position.organization_id == organization_id,
                    Position.status == "active",
                    Position.deleted_at.is_(None),
                )
            )
        ).all()
    }
    offices = {
        row.code: row.id
        for row in (
            await db.scalars(
                select(Office).where(
                    Office.organization_id == organization_id,
                    Office.status == "active",
                    Office.deleted_at.is_(None),
                )
            )
        ).all()
    }
    return departments, positions, offices


async def import_employees(
    db: AsyncSession,
    ctx: TenantContext,
    organization_id: UUID,
    content: bytes,
    *,
    dry_run: bool,
    atomic: bool,
    request: Request | None = None,
) -> ImportResult:
    settings = get_settings()
    ctx.assert_org_access(organization_id)
    if not ctx.can_manage_organization(organization_id):
        raise ForbiddenError("HR or super admin permission required")
    ctx.assert_read_only()
    if len(content) > settings.max_upload_bytes:
        raise ValidationError("CSV file is too large")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text), strict=True)
    try:
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or set(headers) not in (
            set(HEADERS),
            set(LEGACY_HEADERS),
        ):
            raise ValidationError("Invalid CSV header. Expected: " + ",".join(HEADERS))
        raw_rows = []
        for raw in reader:
            raw_rows.append((reader.line_num, raw))
            if len(raw_rows) > settings.max_import_rows:
                raise ValidationError(f"CSV exceeds maximum of {settings.max_import_rows} rows")
    except csv.Error as exc:
        raise ValidationError(f"Invalid CSV near line {reader.line_num}") from exc
    if not raw_rows:
        raise ValidationError("CSV must contain at least one employee")

    organization_stmt = select(Organization.id).where(
        Organization.id == organization_id,
        Organization.deleted_at.is_(None),
    )
    if not dry_run:
        organization_stmt = organization_stmt.with_for_update()
    if await db.scalar(organization_stmt) is None:
        raise NotFoundError("Organization not found")

    existing_numbers = {
        e.employee_number: e
        for e in await db.scalars(
            select(Employee).where(
                Employee.organization_id == organization_id,
                Employee.employee_number.in_(
                    {(raw.get("employee_number") or "").strip() for _, raw in raw_rows}
                ),
            )
        )
    }
    existing_emails = {
        value.lower()
        for value in (
            await db.scalars(
                select(Employee.email).where(
                    Employee.organization_id == organization_id,
                    Employee.email.is_not(None),
                )
            )
        ).all()
        if value
    }
    departments, positions, offices = await _load_lookups(db, organization_id)

    parsed: list[_ParsedRow] = []
    seen_numbers: set[str] = set()
    seen_emails: set[str] = set()
    for index, raw in raw_rows:
        row = _ParsedRow(
            number=index, values={key: (raw.get(key) or "").strip() for key in HEADERS}
        )
        values = row.values
        if any(value.strip() for value in raw.get(None, [])):
            row.errors.append(ImportErrorItem(row=index, field="csv", message="too many columns"))
        for key, limit in {
            "employee_number": 50,
            "full_name": 150,
            "phone": 50,
            "email": 255,
        }.items():
            if len(values[key]) > limit:
                row.errors.append(
                    ImportErrorItem(row=index, field=key, message=f"maximum {limit} characters")
                )
        values["service_line"] = values["service_line"].lower() or "security"
        if values["service_line"] not in {"security", "cleaning", "manpower"}:
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="service_line",
                    message="invalid service line",
                    value=values["service_line"],
                )
            )
        if not values["employee_number"]:
            row.errors.append(
                ImportErrorItem(row=index, field="employee_number", message="required")
            )
        elif not re.fullmatch(r"[A-Za-z0-9_-]+", values["employee_number"]):
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="employee_number",
                    message="invalid characters",
                    value=values["employee_number"],
                )
            )
        elif (
            values["employee_number"] in seen_numbers
            or values["employee_number"] in existing_numbers
        ):
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="employee_number",
                    message="duplicate employee number",
                    value=values["employee_number"],
                )
            )
        else:
            seen_numbers.add(values["employee_number"])

        if not values["full_name"]:
            row.errors.append(ImportErrorItem(row=index, field="full_name", message="required"))

        email = _parse_email(values["email"], "email", row)
        if email:
            if email in seen_emails or email in existing_emails:
                row.errors.append(
                    ImportErrorItem(
                        row=index, field="email", message="duplicate email", value=values["email"]
                    )
                )
            else:
                seen_emails.add(email)
        values["email"] = email

        if values["gender"] and values["gender"] not in {"male", "female", "other"}:
            row.errors.append(
                ImportErrorItem(
                    row=index, field="gender", message="invalid gender", value=values["gender"]
                )
            )
        if values["employment_type"] and values["employment_type"] not in {
            "full_time",
            "part_time",
            "contract",
            "intern",
        }:
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="employment_type",
                    message="invalid employment type",
                    value=values["employment_type"],
                )
            )
        if values["employment_status"] and values["employment_status"] not in {
            "active",
            "onboarding",
            "on_leave",
            "terminated",
        }:
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="employment_status",
                    message="invalid employment status",
                    value=values["employment_status"],
                )
            )

        values["date_of_birth"] = _parse_date(values["date_of_birth"], "date_of_birth", row)
        values["hire_date"] = _parse_date(values["hire_date"], "hire_date", row)

        if values["department_code"] and values["department_code"] not in departments:
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="department_code",
                    message="unknown department code",
                    value=values["department_code"],
                )
            )
        if values["position_code"] and values["position_code"] not in positions:
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="position_code",
                    message="unknown position code",
                    value=values["position_code"],
                )
            )
        office_codes = [
            code.strip()
            for code in values["office_codes"].replace(";", "|").split("|")
            if code.strip()
        ]
        unknown_offices = [code for code in office_codes if code not in offices]
        if unknown_offices:
            row.errors.append(
                ImportErrorItem(
                    row=index,
                    field="office_codes",
                    message="unknown office codes: " + ",".join(unknown_offices),
                    value=values["office_codes"],
                )
            )
        values["office_ids"] = list(
            dict.fromkeys(offices[code] for code in office_codes if code in offices)
        )
        values["department_id"] = departments.get(values["department_code"])
        values["position_id"] = positions.get(values["position_code"])
        parsed.append(row)

    valid_rows = [row for row in parsed if not row.errors]
    invalid_rows = [row for row in parsed if row.errors]
    errors = [error for row in invalid_rows for error in row.errors]

    codes = {
        "department_id": {v: k for k, v in departments.items()},
        "position_id": {v: k for k, v in positions.items()},
    }

    def preview(row):
        values = row.values
        existing = existing_numbers.get(values["employee_number"])
        differences = []
        changes = {}
        if existing and not existing.deleted_at:
            for key in ("full_name", "service_line", "hire_date", "department_id", "position_id"):
                if getattr(existing, key) != values[key]:
                    differences.append(key)
                    if not ctx.is_super_admin:
                        old = getattr(existing, key)
                        new = values[key]
                        if key in codes:
                            old = codes[key].get(old, "Nonaktif" if old else "")
                            new = values[key.replace("_id", "_code")]
                        changes[key] = [str(old or "—"), str(new or "—")]
        return ImportPreviewItem(
            row=row.number,
            employee_number=values["employee_number"],
            full_name=values["full_name"],
            service_line=values["service_line"],
            differences=differences,
            changes=changes,
            outcome="conflict" if existing else "invalid" if row.errors else "new",
        )

    summary = ImportResult(
        total_rows=len(parsed),
        valid_rows=len(valid_rows),
        invalid_rows=len(invalid_rows),
        created=0,
        skipped=len(invalid_rows),
        dry_run=dry_run,
        errors=errors,
        preview=[preview(row) for row in parsed],
    )

    if dry_run or (atomic and invalid_rows):
        summary.skipped = len(parsed)
        await log_audit(
            db,
            ctx,
            action="employee_import.validated",
            resource_type="employee_import",
            organization_id=organization_id,
            after={
                "total_rows": summary.total_rows,
                "valid_rows": summary.valid_rows,
                "invalid_rows": summary.invalid_rows,
                "dry_run": dry_run,
            },
            request=request,
        )
        return summary

    from app.services import placement_service
    from app.services.employee_identity import record

    async def save(row):
        values = row.values
        employee = Employee(
            organization_id=organization_id,
            employee_number=values["employee_number"],
            full_name=values["full_name"],
            email=values["email"],
            phone=values["phone"] or None,
            gender=values["gender"] or None,
            date_of_birth=values["date_of_birth"],
            hire_date=values["hire_date"],
            employment_type=values["employment_type"] or "full_time",
            employment_status=values["employment_status"] or "active",
            service_line=values["service_line"],
            status="inactive" if values["employment_status"] == "terminated" else "active",
            department_id=values["department_id"],
            position_id=values["position_id"],
        )
        db.add(employee)
        await db.flush()
        record(db, employee, source="import")
        for office_id in values["office_ids"]:
            db.add(
                EmployeeOffice(
                    employee_id=employee.id,
                    organization_id=organization_id,
                    office_id=office_id,
                    is_primary=office_id == values["office_ids"][0],
                )
            )
        if values["office_ids"]:
            await placement_service.snapshot(db, employee, ctx.user.id, "import")
        await db.flush()
        return employee

    outcomes = {item.row: item for item in summary.preview}
    for row in valid_rows:
        if atomic:
            employee = await save(row)
        else:
            try:
                async with db.begin_nested():
                    employee = await save(row)
            except IntegrityError:
                outcomes[row.number].outcome = "failed"
                summary.invalid_rows += 1
                summary.skipped += 1
                summary.valid_rows -= 1
                summary.errors.append(
                    ImportErrorItem(
                        row=row.number,
                        field="csv",
                        message="Data tidak dapat disimpan. Periksa konflik dan validasi ulang.",
                    )
                )
                continue
        outcomes[row.number].outcome = "created"
        summary.imported_ids.append(employee.id)
        summary.created += 1

    if not atomic and summary.invalid_rows:
        retry = io.StringIO()
        writer = csv.writer(retry)
        writer.writerow(headers)
        for line, raw in raw_rows:
            if outcomes[line].outcome == "created":
                continue
            cells = []
            for field_name in headers:
                cell = raw.get(field_name) or ""
                if cell.lstrip().startswith(("=", "+", "-", "@")) or cell.startswith(
                    ("\t", "\r", "\n")
                ):
                    cell = "'" + cell
                cells.append(cell)
            writer.writerow(cells)
        summary.retry_csv = retry.getvalue()

    await log_audit(
        db,
        ctx,
        action="employee_import.completed",
        resource_type="employee_import",
        organization_id=organization_id,
        after={
            "total_rows": summary.total_rows,
            "created": summary.created,
            "skipped": summary.skipped,
            "dry_run": dry_run,
        },
        request=request,
    )
    return summary
