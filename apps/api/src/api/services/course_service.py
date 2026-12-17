import logging
import uuid

from botocore.exceptions import ClientError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.core.errors import BadRequestError, NotFoundError
from api.integrations.storage import storage
from api.repositories import course_repository, deadline_repository, material_repository
from api.schemas.course import CourseCreateRequest, CourseDetailOut, CourseOut, DeadlineOut
from api.schemas.material import MaterialOut

logger = logging.getLogger(__name__)


async def list_courses(db: AsyncSession, user_id: uuid.UUID) -> list[CourseOut]:
    rows = await course_repository.list_with_file_counts(db, user_id)
    return [
        CourseOut(
            id=course.id,
            source=course.source,
            canvas_id=course.canvas_id,
            name=course.name,
            code=course.code,
            file_count=file_count,
        )
        for course, file_count in rows
    ]


async def create_course(
    db: AsyncSession,
    user_id: uuid.UUID,
    payload: CourseCreateRequest,
) -> CourseOut:
    name = payload.name.strip()
    if not name:
        raise BadRequestError("Course name is required.")
    if len(name) > 100:
        raise BadRequestError("Course name must be 100 characters or fewer.")

    code = payload.code.strip() if payload.code is not None else None
    if code == "":
        code = None
    if code is not None and len(code) > 64:
        raise BadRequestError("Course code must be 64 characters or fewer.")

    course = await course_repository.create(
        db,
        user_id=user_id,
        name=name,
        code=code,
        source="manual",
    )
    return CourseOut(
        id=course.id,
        source=course.source,
        canvas_id=course.canvas_id,
        name=course.name,
        code=course.code,
        file_count=0,
    )


async def get_course_detail(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
) -> CourseDetailOut:
    course = await course_repository.get_by_id(db, user_id, course_id)
    if course is None:
        raise NotFoundError("Course not found.")

    materials = await material_repository.list_by_course(db, user_id, course_id)
    deadlines = await deadline_repository.list_by_course(db, course_id)
    return CourseDetailOut(
        id=course.id,
        source=course.source,
        canvas_id=course.canvas_id,
        name=course.name,
        code=course.code,
        file_count=len(materials),
        materials=[MaterialOut.model_validate(m) for m in materials],
        deadlines=[DeadlineOut.model_validate(d) for d in deadlines],
    )


async def delete_course(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
) -> None:
    course = await course_repository.get_by_id(db, user_id, course_id)
    if course is None:
        raise NotFoundError("Course not found.")
    if course.source != "manual":
        raise BadRequestError("Only manual courses can be deleted.")

    materials = await material_repository.list_by_course(db, user_id, course_id)
    object_keys = [m.object_key for m in materials]

    await course_repository.delete(db, course)

    for key in object_keys:
        try:
            await run_in_threadpool(storage.delete_object, key)
        except ClientError:
            logger.warning("Failed to delete storage object %s for deleted course %s", key, course_id)
