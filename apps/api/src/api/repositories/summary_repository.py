from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.material import Material
from api.models.study import Summary


async def get_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    summary_id: uuid.UUID,
) -> tuple[Summary, Material] | None:
    stmt = (
        select(Summary, Material)
        .join(Material, Material.id == Summary.material_id)
        .where(Summary.id == summary_id, Summary.user_id == user_id)
    )
    result = await db.execute(stmt)
    row = result.first()
    if row is None:
        return None
    return row[0], row[1]


async def get_by_material_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
) -> Summary | None:
    stmt = select(Summary).where(
        Summary.material_id == material_id,
        Summary.user_id == user_id,
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def list_by_user(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID | None = None,
) -> list[tuple[Summary, Material]]:
    stmt = (
        select(Summary, Material)
        .join(Material, Material.id == Summary.material_id)
        .where(Summary.user_id == user_id)
        .order_by(Summary.created_at.desc())
    )
    if course_id is not None:
        stmt = stmt.where(Material.course_id == course_id)
    result = await db.execute(stmt)
    return [(summary, material) for summary, material in result.all()]


async def create(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
    content: dict[str, Any],
) -> Summary:
    summary = Summary(
        id=uuid.uuid4(),
        user_id=user_id,
        material_id=material_id,
        content=content,
    )
    db.add(summary)
    await db.commit()
    await db.refresh(summary)
    return summary
