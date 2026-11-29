from collections.abc import Iterator
from typing import Annotated, Any
from urllib.parse import quote
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.db import get_db
from api.core.deps import current_user
from api.schemas.auth import UserOut
from api.services import material_service

router = APIRouter(prefix="/files", tags=["files"])

_STREAM_CHUNK_SIZE = 65536


def _iter_stream(body_stream: Any) -> Iterator[bytes]:
    try:
        while chunk := body_stream.read(_STREAM_CHUNK_SIZE):
            yield chunk
    finally:
        body_stream.close()


def _content_disposition_inline(filename: str) -> str:
    ascii_fallback = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "file"
    utf8_quoted = quote(filename, safe="")
    return f'inline; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_quoted}'


@router.get("/{material_id}")
async def get_file(
    material_id: uuid.UUID,
    user: Annotated[UserOut, Depends(current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    material, body_stream = await material_service.get_file_download(db, user.id, material_id)
    headers = {
        "Content-Disposition": _content_disposition_inline(material.filename),
        "Content-Length": str(material.size_bytes),
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(
        _iter_stream(body_stream),
        media_type=material.mime,
        headers=headers,
    )
