from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.routers.auth import _clear_session_cookie
from api.schemas.account import (
    AccountDeleteRequest,
    PasswordChangeRequest,
    SettingsOut,
    SettingsUpdateRequest,
)
from api.schemas.auth import MessageResponse, UserOut
from api.services import account_service

router = APIRouter(tags=["account"])


@router.get("/settings", response_model=SettingsOut)
async def get_settings(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SettingsOut:
    return await account_service.get_settings(db, user.id)


@router.put("/settings", response_model=UserOut)
async def update_settings(
    payload: SettingsUpdateRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserOut:
    return await account_service.update_profile(db, user.id, payload)


@router.put("/settings/password", response_model=MessageResponse)
async def change_password(
    payload: PasswordChangeRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await account_service.change_password(db, user.id, payload)
    return MessageResponse(detail="Password updated.")


@router.delete("/account", response_model=MessageResponse)
async def delete_account(
    payload: AccountDeleteRequest,
    response: Response,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await account_service.delete_account(db, user.id, payload)
    _clear_session_cookie(response)
    return MessageResponse(detail="Your account and all your data were deleted.")
