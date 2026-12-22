from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SaveAreaTemplate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    source_office_id: UUID
    name: str = Field(min_length=1, max_length=150)
    category: str | None = Field(default=None, max_length=80)


class ApplyAreaTemplate(BaseModel):
    template_id: UUID | None = None
    source_office_id: UUID | None = None
    target_office_ids: list[UUID] = Field(min_length=1, max_length=30)
    preview_token: str | None = Field(default=None, min_length=64, max_length=64)

    @model_validator(mode="after")
    def validate_source(self):
        if bool(self.template_id) == bool(self.source_office_id):
            raise ValueError("Pilih tepat satu sumber template atau site.")
        if len(set(self.target_office_ids)) != len(self.target_office_ids):
            raise ValueError("Site tujuan tidak boleh duplikat.")
        return self


class WeekRule(BaseModel):
    area_id: UUID
    shift_id: UUID
    weekday: int = Field(ge=0, le=6)
    supervisor_id: UUID | None = None
    start_offset_minutes: int = Field(default=0, ge=0, lt=1440)
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)


class SaveWeekPattern(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=150)
    rules: list[WeekRule] = Field(min_length=1, max_length=100)
    expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def unique_packages(self):
        keys = [(rule.area_id, rule.shift_id, rule.weekday) for rule in self.rules]
        if len(keys) != len(set(keys)):
            raise ValueError("Satu paket hanya boleh muncul sekali pada hari dan shift yang sama.")
        return self


class RunWeekPattern(BaseModel):
    week_start: date
    preview_token: str | None = Field(default=None, min_length=64, max_length=64)

    @model_validator(mode="after")
    def monday(self):
        if self.week_start.weekday() != 0:
            raise ValueError("Pilih hari Senin sebagai awal minggu.")
        return self


class ContractChecklistItem(BaseModel):
    area_code: str = Field(min_length=1, max_length=50)
    item_code: str = Field(min_length=1, max_length=50)


class PublishStandardVersion(BaseModel):
    source_office_id: UUID
    expected_version: int = Field(ge=1)
    required_items: list[ContractChecklistItem] = Field(default_factory=list, max_length=2000)


class ScheduleStandard(BaseModel):
    template_id: UUID
    version: int = Field(ge=1)
    office_ids: list[UUID] = Field(min_length=1, max_length=30)
    effective_date: date
    preview_token: str | None = Field(default=None, min_length=64, max_length=64)

    @model_validator(mode="after")
    def unique_sites(self):
        if len(set(self.office_ids)) != len(self.office_ids):
            raise ValueError("Site tujuan tidak boleh duplikat.")
        return self
