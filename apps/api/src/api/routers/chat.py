from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import ai_quota, current_user
from api.schemas.auth import UserOut
from api.schemas.chat import ChatRequest, ChatResponse, QuotaOut
from api.services import ai_usage_service, chat_service

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/quota", response_model=QuotaOut)
async def get_quota(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QuotaOut:
    return await ai_usage_service.get_quota_status(db, user.id)


@router.post("", response_model=ChatResponse)
async def ask_assistant(
    payload: ChatRequest,
    user: Annotated[UserOut, Depends(current_user)],
    remaining_quota: Annotated[int, Depends(ai_quota)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ChatResponse:
    return await chat_service.ask(db, user.id, payload, remaining_quota)
