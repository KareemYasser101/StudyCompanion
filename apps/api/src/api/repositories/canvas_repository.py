import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.user import CanvasConnection


async def get_by_user_id(db: AsyncSession, user_id: uuid.UUID) -> CanvasConnection | None:
    result = await db.execute(
        select(CanvasConnection).where(CanvasConnection.user_id == user_id)
    )
    return result.scalar_one_or_none()
