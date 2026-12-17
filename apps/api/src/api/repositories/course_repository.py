import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.course import Course
from api.models.material import Material


async def list_with_file_counts(db: AsyncSession, user_id: uuid.UUID) -> list[tuple[Course, int]]:
    stmt = (
        select(Course, func.count(Material.id))
        .outerjoin(Material, Material.course_id == Course.id)
        .where(Course.user_id == user_id)
        .group_by(Course.id)
        .order_by(Course.name.asc())
    )
    result = await db.execute(stmt)
    return [(course, int(count)) for course, count in result.all()]


async def get_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
) -> Course | None:
    stmt = select(Course).where(Course.id == course_id, Course.user_id == user_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    code: str | None,
    source: str = "manual",
) -> Course:
    course = Course(user_id=user_id, name=name, code=code, source=source)
    db.add(course)
    await db.commit()
    await db.refresh(course)
    return course


async def upsert_canvas_course(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    canvas_id: str,
    name: str,
    code: str | None,
) -> Course:
    stmt = (
        pg_insert(Course)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            source="canvas",
            canvas_id=canvas_id,
            name=name[:255],
            code=code[:64] if code else None,
        )
        .on_conflict_do_update(
            constraint="uq_courses_user_canvas",
            set_={
                "name": name[:255],
                "code": code[:64] if code else None,
            },
        )
        .returning(Course)
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.scalar_one()


async def delete(db: AsyncSession, course: Course) -> None:
    await db.delete(course)
    await db.commit()
