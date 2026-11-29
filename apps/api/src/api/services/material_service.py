import asyncio
from collections.abc import Sequence
import hashlib
import logging
from pathlib import PurePosixPath
import re
from typing import Any
import uuid

from botocore.exceptions import ClientError
from fastapi import UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from tenacity import AsyncRetrying, stop_after_attempt, wait_exponential

from api.core.errors import (
    BadRequestError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from api.integrations import llm, parsers
from api.integrations.storage import storage
from api.models.material import Chunk
from api.repositories import chunk_repository, course_repository, material_repository
from api.schemas.material import (
    ChunkTextOut,
    MaterialChunksOut,
    MaterialOut,
    MaterialUploadItemResult,
    MaterialUploadResponse,
)

logger = logging.getLogger(__name__)

MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
MAX_UPLOAD_FILES = 10
EXTRACT_TIMEOUT_SECONDS = 120
CHUNK_SIZE_CHARS = 3200
CHUNK_OVERLAP_CHARS = 400
EMBEDDING_BATCH_SIZE = 64
EMBED_RETRY_ATTEMPTS = 3
EMBED_RETRY_MIN_WAIT = 1.0
EMBED_RETRY_MAX_WAIT = 8.0

UNSUPPORTED_TYPE_MSG = "Only PDF and PPTX files are supported."
FILE_TOO_LARGE_MSG = "File exceeds the 50 MB size limit."
DUPLICATE_MSG = "Already uploaded"
NO_TEXT_ERROR = "No machine-readable text found (scanned documents are not supported)."

_READ_CHUNK_BYTES = 1024 * 1024
_CONTROL_AND_UNSAFE_RE = re.compile(r"[\x00-\x1f\x7f\"\\/]+")


def _sanitize_filename(raw: str | None) -> str:
    base = PurePosixPath((raw or "").replace("\\", "/")).name
    cleaned = _CONTROL_AND_UNSAFE_RE.sub("_", base).strip(" .")
    if not cleaned:
        return "untitled"
    if len(cleaned) <= 255:
        return cleaned
    stem = PurePosixPath(cleaned).stem
    suffix = PurePosixPath(cleaned).suffix[:32]
    max_stem = 255 - len(suffix)
    return f"{stem[:max_stem]}{suffix}"


async def _read_upload_bounded(upload: UploadFile, max_bytes: int) -> bytes | None:
    chunks: list[bytes] = []
    total = 0
    while True:
        piece = await upload.read(_READ_CHUNK_BYTES)
        if not piece:
            break
        total += len(piece)
        if total > max_bytes:
            return None
        chunks.append(piece)
    return b"".join(chunks)


def _delete_storage_quietly(object_key: str) -> None:
    try:
        storage.delete_object(object_key)
    except ClientError:
        logger.warning("Failed to delete object '%s' from storage.", object_key)


async def upload_materials(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    files: Sequence[UploadFile],
) -> tuple[MaterialUploadResponse, list[uuid.UUID]]:
    course = await course_repository.get_by_id(db, user_id, course_id)
    if course is None:
        raise NotFoundError("Course not found.")

    if len(files) == 0:
        raise BadRequestError("Please select at least one file to upload.")
    if len(files) > MAX_UPLOAD_FILES:
        raise BadRequestError(f"You can upload at most {MAX_UPLOAD_FILES} files at a time.")

    results: list[MaterialUploadItemResult] = []
    accepted_ids: list[uuid.UUID] = []
    seen_hashes: set[str] = set()

    for upload in files:
        filename = _sanitize_filename(upload.filename)
        data = await _read_upload_bounded(upload, MAX_FILE_SIZE_BYTES)
        if data is None:
            results.append(
                MaterialUploadItemResult(
                    filename=filename,
                    status="rejected",
                    status_code=413,
                    reason=FILE_TOO_LARGE_MSG,
                )
            )
            continue

        kind = parsers.detect_type(data)
        if kind is None:
            results.append(
                MaterialUploadItemResult(
                    filename=filename,
                    status="rejected",
                    status_code=415,
                    reason=UNSUPPORTED_TYPE_MSG,
                )
            )
            continue

        digest = hashlib.sha256(data).hexdigest()
        existing = (
            digest in seen_hashes
            or await material_repository.get_by_course_and_sha256(db, course_id, digest) is not None
        )
        if existing:
            results.append(
                MaterialUploadItemResult(
                    filename=filename,
                    status="duplicate",
                    reason=DUPLICATE_MSG,
                )
            )
            continue

        material_id = uuid.uuid4()
        mime = parsers.kind_to_mime(kind)
        object_key = f"{user_id}/{material_id}/{filename}"

        await run_in_threadpool(storage.put_object, object_key, data, mime)

        try:
            material = await material_repository.create(
                db,
                material_id=material_id,
                user_id=user_id,
                course_id=course_id,
                source="upload",
                filename=filename,
                mime=mime,
                object_key=object_key,
                size_bytes=len(data),
                sha256=digest,
                status="pending",
            )
        except IntegrityError:
            await db.rollback()
            await run_in_threadpool(_delete_storage_quietly, object_key)
            results.append(
                MaterialUploadItemResult(
                    filename=filename,
                    status="duplicate",
                    reason=DUPLICATE_MSG,
                )
            )
            continue

        seen_hashes.add(digest)
        accepted_ids.append(material.id)
        results.append(
            MaterialUploadItemResult(
                filename=filename,
                status="accepted",
                material=MaterialOut.model_validate(material),
            )
        )

    if len(files) == 1 and results[0].status == "rejected":
        if results[0].status_code == 415:
            raise UnsupportedMediaTypeError(UNSUPPORTED_TYPE_MSG)
        if results[0].status_code == 413:
            raise PayloadTooLargeError(FILE_TOO_LARGE_MSG)

    return MaterialUploadResponse(results=results), accepted_ids


async def list_materials(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
) -> list[MaterialOut]:
    course = await course_repository.get_by_id(db, user_id, course_id)
    if course is None:
        raise NotFoundError("Course not found.")

    materials = await material_repository.list_by_course(db, user_id, course_id)
    return [MaterialOut.model_validate(m) for m in materials]


async def delete_material(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
) -> None:
    material = await material_repository.get_by_id(db, user_id, material_id)
    if material is None:
        raise NotFoundError("Material not found.")

    object_key = material.object_key
    await material_repository.delete(db, material)
    await run_in_threadpool(_delete_storage_quietly, object_key)


async def retry_material(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
) -> MaterialOut:
    material = await material_repository.get_by_id(db, user_id, material_id)
    if material is None:
        raise NotFoundError("Material not found.")
    if material.status != "failed":
        raise BadRequestError("Only failed materials can be retried.")

    await chunk_repository.delete_by_material(db, material.id, commit=False)
    material.status = "pending"
    material.error = None
    await db.commit()
    await db.refresh(material)
    return MaterialOut.model_validate(material)


async def get_material_chunks(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
    page: int,
) -> MaterialChunksOut:
    material = await material_repository.get_by_id(db, user_id, material_id)
    if material is None:
        raise NotFoundError("Material not found.")

    chunks = await chunk_repository.list_by_material_and_page(db, user_id, material_id, page)
    return MaterialChunksOut(
        material_id=material.id,
        filename=material.filename,
        mime=material.mime,
        page=page,
        chunks=[ChunkTextOut.model_validate(chunk) for chunk in chunks],
    )


async def get_file_download(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
) -> tuple[MaterialOut, Any]:
    material = await material_repository.get_by_id(db, user_id, material_id)
    if material is None:
        raise NotFoundError("File not found.")

    try:
        body_stream = await run_in_threadpool(storage.stream_object, material.object_key)
    except ClientError as exc:
        error_code = str(exc.response.get("Error", {}).get("Code", ""))
        if error_code in {"404", "NoSuchKey", "NotFound"}:
            raise NotFoundError("File not found in storage.") from exc
        raise

    return MaterialOut.model_validate(material), body_stream


async def prepare_unfinished_materials_for_recovery(db: AsyncSession) -> list[uuid.UUID]:
    unfinished = await material_repository.list_unfinished(db)
    if not unfinished:
        return []

    material_ids = [material.id for material in unfinished]
    await chunk_repository.delete_by_materials(db, material_ids, commit=False)
    for material in unfinished:
        material.status = "pending"
        material.error = None
    await db.commit()
    return material_ids


def _split_pages_into_chunks(pages: Sequence[parsers.Page]) -> list[tuple[int, str]]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE_CHARS,
        chunk_overlap=CHUNK_OVERLAP_CHARS,
    )
    items: list[tuple[int, str]] = []
    for page in pages:
        for piece in splitter.split_text(page.text):
            cleaned = piece.strip()
            if cleaned:
                items.append((page.number, cleaned))
    return items


async def _embed_in_batches(texts: list[str]) -> list[list[float]]:
    embeddings_model = llm.get_embeddings()
    vectors: list[list[float]] = []

    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = texts[start : start + EMBEDDING_BATCH_SIZE]
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(EMBED_RETRY_ATTEMPTS),
            wait=wait_exponential(
                multiplier=1,
                min=EMBED_RETRY_MIN_WAIT,
                max=EMBED_RETRY_MAX_WAIT,
            ),
            reraise=True,
        ):
            with attempt:
                batch_vectors = await run_in_threadpool(embeddings_model.embed_documents, batch)
                vectors.extend([float(x) for x in vec] for vec in batch_vectors)

    return vectors


async def process_material(db: AsyncSession, material_id: uuid.UUID) -> None:
    material = await material_repository.get_by_id_internal(db, material_id)
    if material is None:
        return

    try:
        await chunk_repository.delete_by_material(db, material_id, commit=False)
        await material_repository.update_status(db, material_id, status="extracting", error=None)

        data = await run_in_threadpool(storage.get_object, material.object_key)

        try:
            pages = await asyncio.wait_for(
                run_in_threadpool(parsers.extract, data, material.mime),
                timeout=EXTRACT_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            await material_repository.update_status(
                db,
                material_id,
                status="failed",
                error=f"File processing timed out after {EXTRACT_TIMEOUT_SECONDS} seconds.",
            )
            return
        except parsers.ParseError:
            logger.warning("Parser failed for material_id=%s", material_id, exc_info=True)
            await material_repository.update_status(
                db,
                material_id,
                status="failed",
                error=NO_TEXT_ERROR,
            )
            return

        if not pages:
            await material_repository.update_status(
                db,
                material_id,
                status="failed",
                error=NO_TEXT_ERROR,
            )
            return

        chunk_items = _split_pages_into_chunks(pages)
        if not chunk_items:
            await material_repository.update_status(
                db,
                material_id,
                status="failed",
                error=NO_TEXT_ERROR,
            )
            return

        await material_repository.update_status(db, material_id, status="embedding", error=None)

        try:
            vectors = await _embed_in_batches([content for _, content in chunk_items])
        except Exception:
            logger.exception("Embedding generation failed for material_id=%s", material_id)
            await material_repository.update_status(
                db,
                material_id,
                status="failed",
                error="Failed to generate embeddings. Please retry later.",
            )
            return

        if len(vectors) != len(chunk_items):
            logger.error(
                "Embedding count mismatch for material_id=%s: expected=%d got=%d",
                material_id,
                len(chunk_items),
                len(vectors),
            )
            await material_repository.update_status(
                db,
                material_id,
                status="failed",
                error="Failed to generate embeddings. Please retry later.",
            )
            return

        current = await material_repository.get_by_id_internal(db, material_id)
        if current is None:
            return

        chunk_rows = [
            Chunk(
                material_id=current.id,
                user_id=current.user_id,
                course_id=current.course_id,
                page_or_slide=page_num,
                content=content,
                embedding=vector,
            )
            for (page_num, content), vector in zip(chunk_items, vectors, strict=True)
        ]
        await chunk_repository.bulk_insert(db, chunk_rows, commit=False)
        current.status = "indexed"
        current.error = None
        await db.commit()
    except Exception:
        logger.exception("Unexpected error processing material_id=%s", material_id)
        await db.rollback()
        await material_repository.update_status(
            db,
            material_id,
            status="failed",
            error="An unexpected error occurred while processing this file.",
        )
