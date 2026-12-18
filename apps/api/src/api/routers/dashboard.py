from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.schemas.auth import UserOut
from api.schemas.dashboard import DashboardOut
from api.services import dashboard_service

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
async def get_dashboard(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DashboardOut:
    return await dashboard_service.get_dashboard(db, user.id)
