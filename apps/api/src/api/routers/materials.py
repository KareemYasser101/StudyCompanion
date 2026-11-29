from typing import Annotated
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.jobs.materials import process_material
from api.schemas.auth import MessageResponse, UserOut
from api.schemas.material import (
    MaterialChunksOut,
    MaterialOut,
    MaterialUploadResponse,
)
from api.services import material_service

router = APIRouter(prefix="/materials", tags=["materials"])


@router.post("", response_model=MaterialUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_materials(
    background_tasks: BackgroundTasks,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    course_id: Annotated[uuid.UUID, Form()],
    files: Annotated[list[UploadFile] | None, File()] = None,
    files_bracket: Annotated[list[UploadFile] | None, File(alias="files[]")] = None,
) -> MaterialUploadResponse:
    all_files = [*(files or []), *(files_bracket or [])]
    response, accepted_ids = await material_service.upload_materials(
        db,
        user.id,
        course_id,
        all_files,
    )
    for material_id in accepted_ids:
        background_tasks.add_task(process_material, material_id)
    return response


@router.get("", response_model=list[MaterialOut])
async def list_materials(
    course_id: Annotated[uuid.UUID, Query()],
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[MaterialOut]:
    return await material_service.list_materials(db, user.id, course_id)


@router.delete("/{material_id}", response_model=MessageResponse)
async def delete_material(
    material_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await material_service.delete_material(db, user.id, material_id)
    return MessageResponse(detail="Material deleted.")


@router.post("/{material_id}/retry", response_model=MaterialOut)
async def retry_material(
    material_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MaterialOut:
    material = await material_service.retry_material(db, user.id, material_id)
    background_tasks.add_task(process_material, material.id)
    return material


@router.get("/{material_id}/chunks", response_model=MaterialChunksOut)
async def get_material_chunks(
    material_id: uuid.UUID,
    page: Annotated[int, Query(ge=1)],
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MaterialChunksOut:
    return await material_service.get_material_chunks(db, user.id, material_id, page)
