from datetime import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.course import Deadline


async def upsert_deadline(
    db: AsyncSession,
    *,
    course_id: uuid.UUID,
    canvas_id: str,
    kind: str,
    title: str,
    due_at: datetime | None,
) -> Deadline:
    stmt = (
        pg_insert(Deadline)
        .values(
            id=uuid.uuid4(),
            course_id=course_id,
            canvas_id=canvas_id,
            kind=kind,
            title=title[:255],
            due_at=due_at,
        )
        .on_conflict_do_update(
            constraint="uq_deadlines_course_kind_canvas",
            set_={
                "title": title[:255],
                "due_at": due_at,
            },
        )
        .returning(Deadline)
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.scalar_one()


async def list_by_course(
    db: AsyncSession,
    course_id: uuid.UUID,
) -> list[Deadline]:
    stmt = (
        select(Deadline)
        .where(Deadline.course_id == course_id)
        .order_by(Deadline.due_at.asc().nulls_last(), Deadline.title.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())
