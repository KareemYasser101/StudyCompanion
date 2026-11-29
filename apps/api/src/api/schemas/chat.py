from typing import Annotated
import uuid

from pydantic import BaseModel, Field, StringConstraints, field_validator


class ChatRequest(BaseModel):
    course_id: uuid.UUID
    material_id: uuid.UUID | None = None
    question: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(...)

    @field_validator("question")
    @classmethod
    def validate_question_length(cls, value: str) -> str:
        if not value:
            raise ValueError("Please enter a question.")
        if len(value) > 2000:
            raise ValueError("Question must be 2,000 characters or fewer.")
        return value


class ChatSourceOut(BaseModel):
    label: str
    material_id: uuid.UUID
    filename: str
    mime: str
    page_or_slide: int


class ChatResponse(BaseModel):
    found: bool
    answer: str
    sources: list[ChatSourceOut]
    remaining_quota: int


class QuotaOut(BaseModel):
    limit: int
    used: int
    remaining: int
