from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
import hashlib
import logging
from pathlib import PurePosixPath
from typing import Any, TypeVar
import uuid

from cryptography.fernet import InvalidToken
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from api.core import security
from api.core.config import settings
from api.core.errors import BadGatewayError, BadRequestError, ConflictError
from api.integrations import parsers
from api.integrations.canvas_client import (
    CanvasAuthError,
    CanvasClient,
    CanvasError,
    CanvasRateLimited,
)
from api.integrations.storage import storage
from api.repositories import (
    canvas_repository,
    course_repository,
    deadline_repository,
    material_repository,
)
from api.schemas.canvas import CanvasConnectOut, CanvasStatusOut
from api.services import material_service

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

RATE_LIMIT_MAX_ATTEMPTS = 5
RATE_LIMIT_MIN_WAIT = 1.0
RATE_LIMIT_MAX_WAIT = 16.0

_SUPPORTED_EXTS = {".pdf", ".pptx"}
_SUPPORTED_MIMES = {parsers.PDF_MIME, parsers.PPTX_MIME}


def _parse_canvas_dt(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _is_supported_canvas_file(file_entry: dict[str, Any]) -> bool:
    content_type = str(file_entry.get("content-type") or file_entry.get("mime_class") or "").lower()
    if content_type in _SUPPORTED_MIMES or content_type in {"pdf", "pptx"}:
        return True
    name = str(file_entry.get("filename") or file_entry.get("display_name") or "").lower()
    return PurePosixPath(name).suffix in _SUPPORTED_EXTS


async def _with_rate_limit_retry(call: Callable[[], Awaitable[_T]]) -> _T:
    async for attempt in AsyncRetrying(
        retry=retry_if_exception_type(CanvasRateLimited),
        stop=stop_after_attempt(RATE_LIMIT_MAX_ATTEMPTS),
        wait=wait_exponential(multiplier=1, min=RATE_LIMIT_MIN_WAIT, max=RATE_LIMIT_MAX_WAIT),
        reraise=True,
    ):
        with attempt:
            return await call()
    raise CanvasRateLimited("Canvas rate limit retries exhausted.")


async def get_status(db: AsyncSession, user_id: uuid.UUID) -> CanvasStatusOut:
    conn = await canvas_repository.get_by_user_id(db, user_id)
    if conn is None:
        return CanvasStatusOut(connected=False)
    return CanvasStatusOut(
        connected=conn.token_status == "valid",
        token_status=conn.token_status,
        import_status=conn.import_status,
        canvas_name=conn.canvas_name,
        last_import_at=conn.last_import_at,
    )


async def connect_token(
    db: AsyncSession,
    user_id: uuid.UUID,
    raw_token: str,
) -> tuple[CanvasConnectOut, bool]:
    """Validate, encrypt, and store a student's Canvas access token (never logs or returns the token)."""
    token = raw_token.strip()
    if len(token) < 8 or any(ch.isspace() for ch in token):
        raise BadRequestError("Canvas token format looks invalid. Paste the full token without spaces.")

    if not settings.canvas_base_url.strip():
        raise BadGatewayError("Canvas server URL is not configured on the backend.")

    try:
        async with CanvasClient(settings.canvas_base_url, token) as client:
            profile = await client.get_self()
            courses = await client.list_active_courses()
    except CanvasAuthError as exc:
        raise BadRequestError(
            "Token invalid or expired. Please generate a new personal access token in Canvas."
        ) from exc
    except CanvasRateLimited as exc:
        raise BadGatewayError("Canvas is temporarily rate-limiting requests. Please try again shortly.") from exc
    except CanvasError as exc:
        logger.warning("Canvas connection failed during token validation: %s", exc)
        raise BadGatewayError("Could not connect to Canvas right now. Please try again.") from exc

    canvas_user_id = str(profile.get("id") or "").strip()
    canvas_name = str(profile.get("name") or profile.get("short_name") or "Canvas Student").strip()
    if not canvas_user_id:
        raise BadGatewayError("Canvas returned an unexpected user profile.")

    active_courses = [c for c in courses if c.get("id") is not None and c.get("name")]
    course_count = len(active_courses)

    encrypted = security.encrypt_token(token)
    should_schedule = course_count > 0
    import_status = "running" if should_schedule else "complete"

    await canvas_repository.upsert(
        db,
        user_id=user_id,
        token_encrypted=encrypted,
        canvas_user_id=canvas_user_id,
        canvas_name=canvas_name[:255],
        token_status="valid",
        import_status=import_status,
    )

    if should_schedule:
        message = f"Connected as {canvas_name}. Importing {course_count} active course{'s' if course_count != 1 else ''}..."
    else:
        message = f"Connected as {canvas_name}, but no active Canvas courses were found."

    return (
        CanvasConnectOut(
            canvas_name=canvas_name,
            course_count=course_count,
            import_status=import_status,
            message=message,
        ),
        should_schedule,
    )


async def trigger_import(db: AsyncSession, user_id: uuid.UUID) -> CanvasStatusOut:
    conn = await canvas_repository.get_by_user_id(db, user_id)
    if conn is None:
        raise BadRequestError("Canvas is not connected. Connect your Canvas token first.")
    if conn.token_status != "valid":
        raise BadRequestError("Your Canvas token is invalid or expired. Please reconnect Canvas.")
    if conn.import_status == "running":
        raise ConflictError("A Canvas import is already running.")

    updated = await canvas_repository.update_status(db, user_id, import_status="running")
    assert updated is not None
    return CanvasStatusOut(
        connected=updated.token_status == "valid",
        token_status=updated.token_status,
        import_status=updated.import_status,
        canvas_name=updated.canvas_name,
        last_import_at=updated.last_import_at,
    )


async def disconnect(db: AsyncSession, user_id: uuid.UUID) -> None:
    await canvas_repository.delete_by_user_id(db, user_id)


async def mark_interrupted_imports_failed(db: AsyncSession) -> int:
    return await canvas_repository.mark_running_imports_failed(db)


async def import_canvas(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Import active courses, deadlines, and PDF/PPTX files from Canvas (called by BackgroundTasks)."""
    conn = await canvas_repository.get_by_user_id(db, user_id)
    if conn is None:
        return

    try:
        token = security.decrypt_token(conn.token_encrypted)
    except InvalidToken:
        logger.warning("Failed to decrypt stored Canvas token for user %s.", user_id)
        await canvas_repository.update_status(
            db, user_id, token_status="invalid", import_status="failed"
        )
        return

    partial = False
    try:
        async with CanvasClient(settings.canvas_base_url, token) as client:
            courses_raw = await _with_rate_limit_retry(client.list_active_courses)

            for course_data in courses_raw:
                cid_raw = course_data.get("id")
                cname = str(course_data.get("name") or "").strip()
                if cid_raw is None or not cname:
                    continue
                canvas_course_id = str(cid_raw)
                ccode = str(course_data.get("course_code") or "").strip() or None

                course = await course_repository.upsert_canvas_course(
                    db,
                    user_id=user_id,
                    canvas_id=canvas_course_id,
                    name=cname,
                    code=ccode,
                )
                course_id = course.id

                # Assignments -> Deadlines
                try:
                    assignments = await _with_rate_limit_retry(
                        lambda ccid=canvas_course_id: client.list_course_assignments(ccid)
                    )
                    for item in assignments:
                        aid = item.get("id")
                        title = str(item.get("name") or "").strip()
                        if aid is None or not title:
                            continue
                        await deadline_repository.upsert_deadline(
                            db,
                            course_id=course_id,
                            canvas_id=str(aid),
                            kind="assignment",
                            title=title,
                            due_at=_parse_canvas_dt(item.get("due_at")),
                        )
                except CanvasAuthError:
                    raise
                except CanvasRateLimited:
                    partial = True
                    logger.warning("Canvas rate-limited assignments for course %s.", canvas_course_id)
                except CanvasError as exc:
                    logger.info("Skipping assignments for course %s: %s", canvas_course_id, exc)

                # Quizzes -> Deadlines
                try:
                    quizzes = await _with_rate_limit_retry(
                        lambda ccid=canvas_course_id: client.list_course_quizzes(ccid)
                    )
                    for item in quizzes:
                        qid = item.get("id")
                        title = str(item.get("title") or "").strip()
                        if qid is None or not title:
                            continue
                        await deadline_repository.upsert_deadline(
                            db,
                            course_id=course_id,
                            canvas_id=str(qid),
                            kind="quiz",
                            title=title,
                            due_at=_parse_canvas_dt(item.get("due_at")),
                        )
                except CanvasAuthError:
                    raise
                except CanvasRateLimited:
                    partial = True
                    logger.warning("Canvas rate-limited quizzes for course %s.", canvas_course_id)
                except CanvasError as exc:
                    logger.info("Skipping quizzes for course %s: %s", canvas_course_id, exc)

                # Files -> Materials + Sequential process_material
                try:
                    files = await _with_rate_limit_retry(
                        lambda ccid=canvas_course_id: client.list_course_files(ccid)
                    )
                except CanvasAuthError:
                    raise
                except CanvasRateLimited:
                    partial = True
                    logger.warning("Canvas rate-limited files for course %s.", canvas_course_id)
                    continue
                except CanvasError as exc:
                    logger.info("Skipping files for course %s: %s", canvas_course_id, exc)
                    continue

                for f_item in files:
                    if not _is_supported_canvas_file(f_item):
                        continue
                    fid_raw = f_item.get("id")
                    dl_url = str(f_item.get("url") or "").strip()
                    raw_name = str(
                        f_item.get("display_name") or f_item.get("filename") or "lecture"
                    ).strip()
                    if fid_raw is None or not dl_url:
                        continue

                    canvas_file_id = str(fid_raw)
                    remote_updated_at = _parse_canvas_dt(
                        f_item.get("updated_at") or f_item.get("modified_at")
                    )

                    existing = await material_repository.get_by_course_and_canvas_file_id(
                        db, course_id, canvas_file_id
                    )
                    if existing is not None and existing.status != "failed":
                        if (
                            remote_updated_at is None
                            or (
                                existing.canvas_updated_at is not None
                                and existing.canvas_updated_at >= remote_updated_at
                            )
                        ):
                            continue

                    try:
                        data = await _with_rate_limit_retry(
                            lambda url=dl_url: client.download_file(url)
                        )
                    except CanvasAuthError:
                        raise
                    except CanvasRateLimited:
                        partial = True
                        logger.warning("Canvas rate-limited download for file %s.", canvas_file_id)
                        continue
                    except CanvasError as exc:
                        partial = True
                        logger.warning("Failed to download Canvas file %s: %s", canvas_file_id, exc)
                        continue

                    if data is None:
                        continue  # exceeds 50 MB limit

                    kind = parsers.detect_type(data)
                    if kind is None:
                        continue

                    digest = hashlib.sha256(data).hexdigest()
                    dup = await material_repository.get_by_course_and_sha256(db, course_id, digest)
                    if dup is not None:
                        if existing is not None and dup.id == existing.id:
                            if remote_updated_at is not None:
                                existing.canvas_updated_at = remote_updated_at
                                await db.commit()
                        continue

                    filename = material_service._sanitize_filename(raw_name)
                    mime = parsers.kind_to_mime(kind)

                    if existing is not None:
                        old_key = existing.object_key
                        new_key = f"{user_id}/{existing.id}/{filename}"
                        await run_in_threadpool(storage.put_object, new_key, data, mime)
                        material = await material_repository.update_canvas_material(
                            db,
                            existing,
                            filename=filename,
                            mime=mime,
                            object_key=new_key,
                            size_bytes=len(data),
                            sha256=digest,
                            canvas_updated_at=remote_updated_at,
                        )
                        if old_key != new_key:
                            await run_in_threadpool(material_service._delete_storage_quietly, old_key)
                    else:
                        material_id = uuid.uuid4()
                        object_key = f"{user_id}/{material_id}/{filename}"
                        await run_in_threadpool(storage.put_object, object_key, data, mime)
                        try:
                            material = await material_repository.create(
                                db,
                                material_id=material_id,
                                user_id=user_id,
                                course_id=course_id,
                                source="canvas",
                                filename=filename,
                                mime=mime,
                                object_key=object_key,
                                size_bytes=len(data),
                                sha256=digest,
                                status="pending",
                                canvas_file_id=canvas_file_id,
                                canvas_updated_at=remote_updated_at,
                            )
                        except IntegrityError:
                            await db.rollback()
                            await run_in_threadpool(
                                material_service._delete_storage_quietly, object_key
                            )
                            continue

                    await material_service.process_material(db, material.id)

        final_status = "partial" if partial else "complete"
        await canvas_repository.update_status(
            db,
            user_id,
            token_status="valid",
            import_status=final_status,
            last_import_at=datetime.now(UTC),
        )
    except CanvasAuthError:
        logger.warning("Canvas token rejected (401) during import for user %s.", user_id)
        await canvas_repository.update_status(
            db,
            user_id,
            token_status="invalid",
            import_status="failed",
        )
    except CanvasRateLimited:
        logger.warning("Canvas import hit rate limit repeatedly for user %s.", user_id)
        await canvas_repository.update_status(
            db,
            user_id,
            import_status="partial",
            last_import_at=datetime.now(UTC),
        )
    except Exception:
        logger.exception("Unexpected error during Canvas import for user %s.", user_id)
        await canvas_repository.update_status(db, user_id, import_status="failed")
