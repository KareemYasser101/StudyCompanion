from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.schemas.auth import UserOut
from api.schemas.summary import SummaryGenerateRequest, SummaryOut
from api.services import summary_service

router = APIRouter(prefix="/summaries", tags=["summaries"])


@router.get("", response_model=list[SummaryOut])
async def list_summaries(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    course_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[SummaryOut]:
    return await summary_service.list_summaries(db, user.id, course_id=course_id)


@router.post("/generate", response_model=SummaryOut)
async def generate_summary(
    payload: SummaryGenerateRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SummaryOut:
    return await summary_service.generate_summary(db, user.id, payload.material_id)


@router.get("/{summary_id}", response_model=SummaryOut)
async def get_summary(
    summary_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SummaryOut:
    return await summary_service.get_summary(db, user.id, summary_id)


@router.get("/{summary_id}/export")
async def export_summary(
    summary_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    filename, markdown = await summary_service.export_summary_markdown(db, user.id, summary_id)
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
