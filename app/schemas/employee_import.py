from uuid import UUID

from pydantic import BaseModel, Field


class ImportErrorItem(BaseModel):
    row: int
    field: str
    message: str
    value: str | None = None


class ImportSummary(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    created: int
    skipped: int
    dry_run: bool
    errors: list[ImportErrorItem] = Field(default_factory=list)


class ImportPreviewItem(BaseModel):
    row: int
    employee_number: str
    full_name: str
    service_line: str
    outcome: str
    changes: dict[str, list[str]] = Field(default_factory=dict)
    differences: list[str] = Field(default_factory=list)


class ImportResult(ImportSummary):
    retry_csv: str | None = None
    imported_ids: list[UUID] = Field(default_factory=list)
    preview: list[ImportPreviewItem] = Field(default_factory=list)
