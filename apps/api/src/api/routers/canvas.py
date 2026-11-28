from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.schemas.auth import UserOut
from api.schemas.canvas import CanvasStatusOut
from api.services import canvas_service

router = APIRouter(prefix="/canvas", tags=["canvas"])


@router.get("/status", response_model=CanvasStatusOut)
async def canvas_status(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CanvasStatusOut:
    return await canvas_service.get_status(db, user.id)
