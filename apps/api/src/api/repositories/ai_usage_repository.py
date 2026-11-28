from datetime import date
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.user import AIUsage


async def get_count(db: AsyncSession, user_id: uuid.UUID, day: date) -> int:
    result = await db.execute(
        select(AIUsage.count).where(AIUsage.user_id == user_id, AIUsage.day == day)
    )
    count = result.scalar_one_or_none()
    return count or 0


async def increment(db: AsyncSession, user_id: uuid.UUID, day: date) -> int:
    stmt = (
        insert(AIUsage)
        .values(user_id=user_id, day=day, count=1)
        .on_conflict_do_update(
            index_elements=[AIUsage.user_id, AIUsage.day],
            set_={"count": AIUsage.count + 1},
        )
        .returning(AIUsage.count)
    )
    result = await db.execute(stmt)
    await db.commit()
    return int(result.scalar_one())
