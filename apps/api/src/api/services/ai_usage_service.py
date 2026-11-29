from datetime import UTC, date, datetime
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.errors import QuotaExceededError
from api.repositories import ai_usage_repository
from api.schemas.chat import QuotaOut


def _current_quota_day(now: datetime | None = None) -> date:
    """Return today's date in the configured quota timezone (default Africa/Cairo)."""
    current = now if now is not None else datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current.astimezone(ZoneInfo(settings.ai_quota_timezone)).date()


async def check_quota(db: AsyncSession, user_id: uuid.UUID) -> int:
    today = _current_quota_day()
    used = await ai_usage_repository.get_count(db, user_id, today)
    if used >= settings.ai_daily_quota:
        raise QuotaExceededError()
    return settings.ai_daily_quota - used


async def record_usage(db: AsyncSession, user_id: uuid.UUID) -> int:
    today = _current_quota_day()
    return await ai_usage_repository.increment(db, user_id, today)


async def get_quota_status(db: AsyncSession, user_id: uuid.UUID) -> QuotaOut:
    today = _current_quota_day()
    limit = settings.ai_daily_quota
    used = await ai_usage_repository.get_count(db, user_id, today)
    remaining = max(0, limit - used)
    return QuotaOut(limit=limit, used=used, remaining=remaining)
