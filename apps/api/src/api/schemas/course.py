from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.material import MaterialOut


class CourseCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str | None = Field(default=None, max_length=64)


class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    title: str
    due_at: datetime | None = None


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: str
    canvas_id: str | None
    name: str
    code: str | None
    file_count: int = 0


class CourseDetailOut(CourseOut):
    materials: list[MaterialOut]
    deadlines: list[DeadlineOut] = Field(default_factory=list)
