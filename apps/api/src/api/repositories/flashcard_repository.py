from collections.abc import Sequence
from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.course import Course
from api.models.study import Flashcard


async def list_by_course(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID | None = None,
) -> list[Flashcard]:
    stmt = select(Flashcard).where(Flashcard.user_id == user_id)
    if course_id is not None:
        stmt = stmt.where(Flashcard.course_id == course_id)
    stmt = stmt.order_by(Flashcard.due_at.asc(), Flashcard.id.asc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def list_due(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    now: datetime,
    course_id: uuid.UUID | None = None,
) -> list[Flashcard]:
    stmt = select(Flashcard).where(
        Flashcard.user_id == user_id,
        Flashcard.due_at <= now,
    )
    if course_id is not None:
        stmt = stmt.where(Flashcard.course_id == course_id)
    stmt = stmt.order_by(Flashcard.due_at.asc(), Flashcard.id.asc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def list_fronts_for_course(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
) -> list[str]:
    stmt = select(Flashcard.front).where(
        Flashcard.user_id == user_id,
        Flashcard.course_id == course_id,
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def bulk_create(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    cards_data: Sequence[dict[str, Any]],
    due_at: datetime,
) -> list[Flashcard]:
    cards: list[Flashcard] = []
    for item in cards_data:
        card = Flashcard(
            id=uuid.uuid4(),
            user_id=user_id,
            course_id=course_id,
            front=item["front"],
            back=item["back"],
            topic=item["topic"],
            source=item["source"],
            ease=2.5,
            interval_days=0,
            repetitions=0,
            due_at=due_at,
        )
        db.add(card)
        cards.append(card)
    await db.commit()
    for card in cards:
        await db.refresh(card)
    return cards


async def get_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    card_id: uuid.UUID,
) -> Flashcard | None:
    stmt = select(Flashcard).where(
        Flashcard.id == card_id,
        Flashcard.user_id == user_id,
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def save(db: AsyncSession, card: Flashcard) -> Flashcard:
    await db.commit()
    await db.refresh(card)
    return card


async def delete(db: AsyncSession, card: Flashcard) -> None:
    await db.delete(card)
    await db.commit()


async def list_decks_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    now: datetime,
) -> list[tuple[uuid.UUID, str, int, int]]:
    stmt = (
        select(
            Course.id,
            Course.name,
            func.count(Flashcard.id),
            func.coalesce(
                func.sum(case((Flashcard.due_at <= now, 1), else_=0)),
                0,
            ),
        )
        .outerjoin(
            Flashcard,
            (Flashcard.course_id == Course.id) & (Flashcard.user_id == user_id),
        )
        .where(Course.user_id == user_id)
        .group_by(Course.id, Course.name)
        .order_by(Course.name.asc())
    )
    result = await db.execute(stmt)
    return [
        (course_id, course_name, int(total), int(due))
        for course_id, course_name, total, due in result.all()
    ]
