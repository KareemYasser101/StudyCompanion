from datetime import UTC, datetime
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import QuotaExceededError
from api.repositories import ai_usage_repository


async def check_quota(db: AsyncSession, user_id: uuid.UUID) -> int:
    today = datetime.now(UTC).date()
    used = await ai_usage_repository.get_count(db, user_id, today)
    if used >= settings.ai_daily_quota:
        raise QuotaExceededError()
    return settings.ai_daily_quota - used


async def record_usage(db: AsyncSession, user_id: uuid.UUID) -> int:
    today = datetime.now(UTC).date()
    return await ai_usage_repository.increment(db, user_id, today)
