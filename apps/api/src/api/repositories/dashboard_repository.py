from datetime import datetime
import uuid

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.course import Course, Deadline
from api.models.material import Material
from api.models.quiz import Quiz, QuizAttempt
from api.models.study import Flashcard


async def count_indexed_materials(db: AsyncSession, user_id: uuid.UUID) -> int:
    stmt = select(func.count(Material.id)).where(
        Material.user_id == user_id, Material.status == "indexed"
    )
    return int((await db.execute(stmt)).scalar_one())


async def average_quiz_score(db: AsyncSession, user_id: uuid.UUID) -> float | None:
    stmt = select(func.avg(QuizAttempt.score)).where(
        QuizAttempt.user_id == user_id,
        QuizAttempt.finished_at.is_not(None),
        QuizAttempt.score.is_not(None),
    )
    value = (await db.execute(stmt)).scalar_one()
    return round(float(value), 2) if value is not None else None


async def due_flashcards_by_course(
    db: AsyncSession, user_id: uuid.UUID, due_before: datetime
) -> list[Row[tuple[uuid.UUID, str, int]]]:
    stmt = (
        select(Course.id, Course.name, func.count(Flashcard.id))
        .join(Flashcard, Flashcard.course_id == Course.id)
        .where(Flashcard.user_id == user_id, Flashcard.due_at < due_before)
        .group_by(Course.id, Course.name)
        .order_by(Course.name.asc())
    )
    return list((await db.execute(stmt)).all())


async def deadlines_between(
    db: AsyncSession, user_id: uuid.UUID, start: datetime, end: datetime
) -> list[Row[tuple[Deadline, str]]]:
    stmt = (
        select(Deadline, Course.name)
        .join(Course, Course.id == Deadline.course_id)
        .where(
            Course.user_id == user_id,
            Deadline.due_at.is_not(None),
            Deadline.due_at >= start,
            Deadline.due_at < end,
        )
        .order_by(Deadline.due_at.asc(), Deadline.title.asc())
    )
    return list((await db.execute(stmt)).all())


async def next_deadline(
    db: AsyncSession, user_id: uuid.UUID, now: datetime
) -> Row[tuple[Deadline, str]] | None:
    stmt = (
        select(Deadline, Course.name)
        .join(Course, Course.id == Deadline.course_id)
        .where(Course.user_id == user_id, Deadline.due_at.is_not(None), Deadline.due_at >= now)
        .order_by(Deadline.due_at.asc(), Deadline.title.asc())
        .limit(1)
    )
    return (await db.execute(stmt)).first()


async def recent_finished_attempts(
    db: AsyncSession, user_id: uuid.UUID, limit: int
) -> list[Row[tuple[QuizAttempt, Quiz, str]]]:
    stmt = (
        select(QuizAttempt, Quiz, Course.name)
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .join(Course, Course.id == Quiz.course_id)
        .where(QuizAttempt.user_id == user_id, QuizAttempt.finished_at.is_not(None))
        .order_by(QuizAttempt.finished_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).all())
