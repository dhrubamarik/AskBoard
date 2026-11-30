from datetime import datetime
from pydantic import BaseModel, ConfigDict


class DatasetResponse(BaseModel):
    id: int
    name: str
    original_filename: str
    row_count: int
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ColumnHealth(BaseModel):
    name: str
    label: str
    type: str
    missing_count: int
    unique_count: int
    min_value: str | None
    max_value: str | None
    examples: list[str]


class HealthReport(BaseModel):
    row_count: int
    column_count: int
    duplicate_count: int
    columns: list[ColumnHealth]
    fixes: list[str]
    warnings: list[str]

class GlossaryTermCreate(BaseModel):
    dataset_id : int
    term: str
    definition: str

class GlossaryTermResponse(BaseModel):
    id: int
    dataset_id: int
    term: str
    definition: str

    model_config = ConfigDict(from_attributes=True)