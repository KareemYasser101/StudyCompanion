from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    source: str
    filename: str
    mime: str
    size_bytes: int
    status: str
    error: str | None
    created_at: datetime


class MaterialUploadItemResult(BaseModel):
    filename: str
    status: Literal["accepted", "rejected", "duplicate"]
    status_code: int | None = None
    reason: str | None = None
    material: MaterialOut | None = None


class MaterialUploadResponse(BaseModel):
    results: list[MaterialUploadItemResult]


class ChunkTextOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    page_or_slide: int
    content: str


class MaterialChunksOut(BaseModel):
    material_id: uuid.UUID
    filename: str
    mime: str
    page: int
    chunks: list[ChunkTextOut]
