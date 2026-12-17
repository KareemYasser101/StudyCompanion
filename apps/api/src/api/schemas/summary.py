from datetime import datetime
import uuid

from pydantic import BaseModel, Field


class SummarySection(BaseModel):
    heading: str
    slide_range: str
    key_points: list[str] = Field(default_factory=list)


class SummaryDefinition(BaseModel):
    term: str
    definition: str
    slide_range: str


class SummaryExample(BaseModel):
    title: str
    description: str
    slide_range: str


class SummaryContent(BaseModel):
    title: str
    overview: str
    sections: list[SummarySection] = Field(default_factory=list)
    definitions: list[SummaryDefinition] = Field(default_factory=list)
    examples: list[SummaryExample] = Field(default_factory=list)


class SummaryGenerateRequest(BaseModel):
    material_id: uuid.UUID


class SummaryOut(BaseModel):
    id: uuid.UUID
    material_id: uuid.UUID
    course_id: uuid.UUID
    filename: str
    content: SummaryContent
    cached: bool = False
    created_at: datetime
    remaining_quota: int | None = None
