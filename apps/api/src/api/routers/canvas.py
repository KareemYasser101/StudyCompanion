from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.jobs.canvas import import_canvas as import_canvas_job
from api.schemas.auth import UserOut
from api.schemas.canvas import CanvasConnectOut, CanvasStatusOut, CanvasTokenConnectRequest
from api.services import canvas_service

router = APIRouter(prefix="/canvas", tags=["canvas"])


@router.post("/token", response_model=CanvasConnectOut)
async def connect_canvas_token(
    payload: CanvasTokenConnectRequest,
    background_tasks: BackgroundTasks,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CanvasConnectOut:
    result, should_schedule = await canvas_service.connect_token(db, user.id, payload.token)
    if should_schedule:
        background_tasks.add_task(import_canvas_job, user.id)
    return result


@router.post("/import", response_model=CanvasStatusOut)
async def trigger_canvas_import(
    background_tasks: BackgroundTasks,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CanvasStatusOut:
    status = await canvas_service.trigger_import(db, user.id)
    background_tasks.add_task(import_canvas_job, user.id)
    return status


@router.get("/status", response_model=CanvasStatusOut)
async def canvas_status(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CanvasStatusOut:
    return await canvas_service.get_status(db, user.id)


@router.delete("/token")
async def disconnect_canvas(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    await canvas_service.disconnect(db, user.id)
    return {"detail": "Canvas disconnected."}
