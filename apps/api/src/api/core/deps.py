from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.db import get_db
from api.core.errors import UnauthorizedError
from api.core.security import decode_access_token
from api.schemas.auth import UserOut
from api.services import ai_usage_service, auth_service


async def current_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserOut:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise UnauthorizedError()

    user_id = decode_access_token(token)
    if user_id is None:
        raise UnauthorizedError()

    user = await auth_service.get_user_by_id(db, user_id)
    if user is None:
        raise UnauthorizedError()

    return user


async def ai_quota(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> int:
    """Verify the user has remaining daily AI requests (429 if exhausted) and return remaining count."""
    return await ai_usage_service.check_quota(db, user.id)
