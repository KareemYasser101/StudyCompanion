from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import ai_quota, current_user
from api.schemas.auth import UserOut
from api.schemas.quiz import (
    AttemptAnswerOut,
    AttemptAnswerRequest,
    AttemptFinishOut,
    QuizAttemptCreateOut,
    QuizDetailOut,
    QuizGenerateRequest,
    QuizGenerateResponse,
    QuizListItemOut,
)
from api.services import quiz_service

router = APIRouter(tags=["quizzes"])


@router.get("/quizzes", response_model=list[QuizListItemOut])
async def list_quizzes(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    course_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[QuizListItemOut]:
    return await quiz_service.list_quizzes(db, user.id, course_id=course_id)


@router.post("/quizzes/generate", response_model=QuizGenerateResponse)
async def generate_quiz(
    payload: QuizGenerateRequest,
    user: Annotated[UserOut, Depends(current_user)],
    _remaining_quota: Annotated[int, Depends(ai_quota)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QuizGenerateResponse:
    return await quiz_service.generate_quiz(db, user.id, payload)


@router.get("/quizzes/{quiz_id}", response_model=QuizDetailOut)
async def get_quiz(
    quiz_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QuizDetailOut:
    return await quiz_service.get_quiz(db, user.id, quiz_id)


@router.post("/quizzes/{quiz_id}/attempts", response_model=QuizAttemptCreateOut)
async def create_attempt(
    quiz_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QuizAttemptCreateOut:
    return await quiz_service.create_retake_attempt(db, user.id, quiz_id)


@router.post("/attempts/{attempt_id}/answers", response_model=AttemptAnswerOut)
async def submit_answer(
    attempt_id: uuid.UUID,
    payload: AttemptAnswerRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AttemptAnswerOut:
    return await quiz_service.submit_answer(db, user.id, attempt_id, payload)


@router.post("/attempts/{attempt_id}/finish", response_model=AttemptFinishOut)
async def finish_attempt(
    attempt_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AttemptFinishOut:
    return await quiz_service.finish_attempt(db, user.id, attempt_id)
