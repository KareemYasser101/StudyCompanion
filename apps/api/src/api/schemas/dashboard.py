from datetime import datetime
import uuid

from pydantic import BaseModel


class DashboardDeadlineOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    course_name: str
    kind: str
    title: str
    due_at: datetime


class DashboardCardsOut(BaseModel):
    flashcards_due_today: int
    average_quiz_score: float | None
    next_deadline: DashboardDeadlineOut | None
    indexed_materials: int


class DueCourseCardsOut(BaseModel):
    course_id: uuid.UUID
    course_name: str
    due_count: int


class DashboardDueTodayOut(BaseModel):
    flashcards: list[DueCourseCardsOut]
    deadlines: list[DashboardDeadlineOut]


class WeakTopicOut(BaseModel):
    topic: str
    course_id: uuid.UUID
    course_name: str
    quiz_id: uuid.UUID
    material_ids: list[str]


class RecentQuizOut(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    quiz_title: str
    course_id: uuid.UUID
    course_name: str
    score: float
    weak_topics: list[str]
    finished_at: datetime


class DashboardOut(BaseModel):
    cards: DashboardCardsOut
    upcoming_deadlines: list[DashboardDeadlineOut]
    due_today: DashboardDueTodayOut
    weak_topics: list[WeakTopicOut]
    recent_quizzes: list[RecentQuizOut]
