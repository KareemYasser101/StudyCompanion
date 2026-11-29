from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.schemas.auth import MessageResponse, UserOut
from api.schemas.course import CourseCreateRequest, CourseDetailOut, CourseOut
from api.services import course_service

router = APIRouter(prefix="/courses", tags=["courses"])


@router.get("", response_model=list[CourseOut])
async def list_courses(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CourseOut]:
    return await course_service.list_courses(db, user.id)


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def create_course(
    payload: CourseCreateRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CourseOut:
    return await course_service.create_course(db, user.id, payload)


@router.get("/{course_id}", response_model=CourseDetailOut)
async def get_course_detail(
    course_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CourseDetailOut:
    return await course_service.get_course_detail(db, user.id, course_id)


@router.delete("/{course_id}", response_model=MessageResponse)
async def delete_course(
    course_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await course_service.delete_course(db, user.id, course_id)
    return MessageResponse(detail="Course deleted.")
