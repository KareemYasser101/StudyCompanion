from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import ai_quota, current_user
from api.schemas.auth import UserOut
from api.schemas.flashcard import (
    FlashcardDeckSummaryOut,
    FlashcardGenerateRequest,
    FlashcardGenerateResponse,
    FlashcardOut,
    FlashcardReviewRequest,
    FlashcardUpdateRequest,
)
from api.services import flashcard_service

router = APIRouter(prefix="/flashcards", tags=["flashcards"])


@router.get("/decks", response_model=list[FlashcardDeckSummaryOut])
async def list_decks(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[FlashcardDeckSummaryOut]:
    return await flashcard_service.list_decks(db, user.id)


@router.get("/due", response_model=list[FlashcardOut])
async def list_due_flashcards(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    course_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[FlashcardOut]:
    return await flashcard_service.list_due_cards(db, user.id, course_id=course_id)


@router.get("", response_model=list[FlashcardOut])
async def list_flashcards(
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    course_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[FlashcardOut]:
    return await flashcard_service.list_cards(db, user.id, course_id=course_id)


@router.post("/generate", response_model=FlashcardGenerateResponse)
async def generate_flashcards(
    payload: FlashcardGenerateRequest,
    user: Annotated[UserOut, Depends(current_user)],
    _remaining_quota: Annotated[int, Depends(ai_quota)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FlashcardGenerateResponse:
    return await flashcard_service.generate_flashcards(db, user.id, payload)


@router.patch("/{card_id}", response_model=FlashcardOut)
async def update_flashcard(
    card_id: uuid.UUID,
    payload: FlashcardUpdateRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FlashcardOut:
    return await flashcard_service.update_flashcard(db, user.id, card_id, payload)


@router.delete("/{card_id}")
async def delete_flashcard(
    card_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    await flashcard_service.delete_flashcard(db, user.id, card_id)
    return {"detail": "Flashcard deleted."}


@router.post("/{card_id}/review", response_model=FlashcardOut)
async def review_flashcard(
    card_id: uuid.UUID,
    payload: FlashcardReviewRequest,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FlashcardOut:
    return await flashcard_service.review_flashcard(db, user.id, card_id, payload)
