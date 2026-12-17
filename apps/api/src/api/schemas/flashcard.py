from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class FlashcardGenerateRequest(BaseModel):
    course_id: uuid.UUID
    material_ids: list[uuid.UUID] = Field(default_factory=list)
    count: int = Field(default=15, ge=5, le=30)


class FlashcardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    front: str
    back: str
    topic: str
    source: dict[str, Any]
    ease: float
    interval_days: int
    repetitions: int
    due_at: datetime


class FlashcardGenerateResponse(BaseModel):
    created_count: int
    skipped_duplicates: int
    message: str
    cards: list[FlashcardOut]
    remaining_quota: int


class FlashcardUpdateRequest(BaseModel):
    front: str | None = Field(default=None, min_length=1, max_length=2000)
    back: str | None = Field(default=None, min_length=1, max_length=4000)
    topic: str | None = Field(default=None, min_length=1, max_length=255)


class FlashcardReviewRequest(BaseModel):
    rating: Literal["again", "hard", "good", "easy"]


class FlashcardDeckSummaryOut(BaseModel):
    course_id: uuid.UUID
    course_name: str
    total_count: int
    due_count: int
