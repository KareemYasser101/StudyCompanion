from collections.abc import Sequence
from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.quiz import AttemptAnswer, Quiz, QuizAttempt, QuizQuestion


async def create_quiz_with_questions_and_attempt(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    title: str,
    difficulty: str,
    material_ids: list[str],
    questions_data: Sequence[dict[str, Any]],
) -> tuple[Quiz, list[QuizQuestion], QuizAttempt]:
    quiz = Quiz(
        id=uuid.uuid4(),
        user_id=user_id,
        course_id=course_id,
        title=title,
        difficulty=difficulty,
        material_ids=material_ids,
    )
    db.add(quiz)

    questions: list[QuizQuestion] = []
    for pos, item in enumerate(questions_data, start=1):
        q = QuizQuestion(
            id=uuid.uuid4(),
            quiz_id=quiz.id,
            position=pos,
            type=item["type"],
            question=item["question"],
            options=item["options"],
            answer=item["answer"],
            explanation=item["explanation"],
            topic=item["topic"],
            source=item["source"],
        )
        db.add(q)
        questions.append(q)

    attempt = QuizAttempt(
        id=uuid.uuid4(),
        quiz_id=quiz.id,
        user_id=user_id,
        question_order=[str(q.id) for q in questions],
    )
    db.add(attempt)

    await db.commit()
    await db.refresh(quiz)
    await db.refresh(attempt)
    return quiz, questions, attempt


async def list_quizzes(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID | None = None,
) -> list[tuple[Quiz, int, float | None]]:
    q_count_sub = (
        select(QuizQuestion.quiz_id, func.count(QuizQuestion.id).label("q_count"))
        .group_by(QuizQuestion.quiz_id)
        .subquery()
    )
    latest_attempt_sub = (
        select(
            QuizAttempt.quiz_id,
            QuizAttempt.score,
            func.row_number()
            .over(partition_by=QuizAttempt.quiz_id, order_by=QuizAttempt.finished_at.desc())
            .label("rn"),
        )
        .where(QuizAttempt.user_id == user_id, QuizAttempt.finished_at.is_not(None))
        .subquery()
    )

    stmt = (
        select(
            Quiz,
            func.coalesce(q_count_sub.c.q_count, 0),
            latest_attempt_sub.c.score,
        )
        .outerjoin(q_count_sub, q_count_sub.c.quiz_id == Quiz.id)
        .outerjoin(
            latest_attempt_sub,
            (latest_attempt_sub.c.quiz_id == Quiz.id) & (latest_attempt_sub.c.rn == 1),
        )
        .where(Quiz.user_id == user_id)
        .order_by(Quiz.created_at.desc())
    )
    if course_id is not None:
        stmt = stmt.where(Quiz.course_id == course_id)

    result = await db.execute(stmt)
    return [(quiz, int(count), score) for quiz, count, score in result.all()]


async def get_quiz_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    quiz_id: uuid.UUID,
) -> Quiz | None:
    stmt = select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def list_questions_by_quiz(
    db: AsyncSession,
    quiz_id: uuid.UUID,
) -> list[QuizQuestion]:
    stmt = (
        select(QuizQuestion)
        .where(QuizQuestion.quiz_id == quiz_id)
        .order_by(QuizQuestion.position.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_question_by_id(
    db: AsyncSession,
    quiz_id: uuid.UUID,
    question_id: uuid.UUID,
) -> QuizQuestion | None:
    stmt = select(QuizQuestion).where(
        QuizQuestion.id == question_id,
        QuizQuestion.quiz_id == quiz_id,
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_attempt(
    db: AsyncSession,
    *,
    quiz_id: uuid.UUID,
    user_id: uuid.UUID,
    question_order: list[str],
) -> QuizAttempt:
    attempt = QuizAttempt(
        id=uuid.uuid4(),
        quiz_id=quiz_id,
        user_id=user_id,
        question_order=question_order,
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)
    return attempt


async def get_attempt_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
) -> QuizAttempt | None:
    stmt = select(QuizAttempt).where(
        QuizAttempt.id == attempt_id,
        QuizAttempt.user_id == user_id,
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def list_attempts_by_quiz(
    db: AsyncSession,
    user_id: uuid.UUID,
    quiz_id: uuid.UUID,
) -> list[QuizAttempt]:
    stmt = (
        select(QuizAttempt)
        .where(QuizAttempt.quiz_id == quiz_id, QuizAttempt.user_id == user_id)
        .order_by(QuizAttempt.started_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def upsert_attempt_answer(
    db: AsyncSession,
    *,
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    answer: str,
    is_correct: bool,
) -> AttemptAnswer:
    stmt = (
        pg_insert(AttemptAnswer)
        .values(
            attempt_id=attempt_id,
            question_id=question_id,
            answer=answer,
            is_correct=is_correct,
        )
        .on_conflict_do_update(
            index_elements=[AttemptAnswer.attempt_id, AttemptAnswer.question_id],
            set_={"answer": answer, "is_correct": is_correct},
        )
        .returning(AttemptAnswer)
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.scalar_one()


async def list_attempt_answers(
    db: AsyncSession,
    attempt_id: uuid.UUID,
) -> list[AttemptAnswer]:
    stmt = select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def finish_attempt(
    db: AsyncSession,
    attempt: QuizAttempt,
    *,
    score: float,
    weak_topics: list[str],
    finished_at: datetime,
) -> QuizAttempt:
    attempt.score = score
    attempt.weak_topics = weak_topics
    attempt.finished_at = finished_at
    await db.commit()
    await db.refresh(attempt)
    return attempt
