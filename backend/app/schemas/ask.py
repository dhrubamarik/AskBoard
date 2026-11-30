from pydantic import BaseModel

class AskRequest(BaseModel):
    question: str

class Plan(BaseModel):
    intent: str
    metrics: list[str]
    group_by: list[str]
    filters: list[str]
    time_range: str | None = None
    columns_used: list[str]