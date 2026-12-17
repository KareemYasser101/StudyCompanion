from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class QuizGenerateRequest(BaseModel):
    course_id: uuid.UUID
    material_ids: list[uuid.UUID] = Field(default_factory=list)
    num_questions: int = Field(default=10, ge=5, le=20)
    question_type: Literal["mcq", "tf", "mixed"] = "mixed"
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    title: str | None = Field(default=None, max_length=255)


class QuizQuestionPublicOut(BaseModel):
    """Public quiz question schema — intentionally omits `answer` and `explanation`."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    type: str
    question: str
    options: list[str]
    topic: str


class QuizAttemptSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    quiz_id: uuid.UUID
    score: float | None
    weak_topics: list[str] | None
    started_at: datetime
    finished_at: datetime | None


class QuizListItemOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    difficulty: str
    question_count: int
    latest_score: float | None = None
    created_at: datetime


class QuizGenerateResponse(BaseModel):
    quiz_id: uuid.UUID
    attempt_id: uuid.UUID
    course_id: uuid.UUID
    title: str
    difficulty: str
    questions: list[QuizQuestionPublicOut]
    remaining_quota: int


class QuizDetailOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    difficulty: str
    material_ids: list[str]
    created_at: datetime
    questions: list[QuizQuestionPublicOut]
    attempts: list[QuizAttemptSummaryOut]


class QuizAttemptCreateOut(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    question_order: list[str]
    questions: list[QuizQuestionPublicOut]


class AttemptAnswerRequest(BaseModel):
    question_id: uuid.UUID
    answer: str = Field(..., min_length=1, max_length=1000)


class AttemptAnswerOut(BaseModel):
    question_id: uuid.UUID
    is_correct: bool
    correct_answer: str
    explanation: str
    topic: str
    source: dict[str, Any]


class AttemptFinishOut(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    score: float
    correct_count: int
    total_questions: int
    weak_topics: list[str]
    finished_at: datetime
