from collections.abc import Sequence
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.material import Chunk


async def delete_by_material(
    db: AsyncSession,
    material_id: uuid.UUID,
    *,
    commit: bool = True,
) -> None:
    await db.execute(delete(Chunk).where(Chunk.material_id == material_id))
    if commit:
        await db.commit()


async def delete_by_materials(
    db: AsyncSession,
    material_ids: Sequence[uuid.UUID],
    *,
    commit: bool = True,
) -> None:
    if not material_ids:
        return
    await db.execute(delete(Chunk).where(Chunk.material_id.in_(list(material_ids))))
    if commit:
        await db.commit()


async def bulk_insert(
    db: AsyncSession,
    chunks: Sequence[Chunk],
    *,
    commit: bool = False,
) -> None:
    if not chunks:
        return
    db.add_all(list(chunks))
    if commit:
        await db.commit()


async def list_by_material_and_page(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
    page: int,
) -> list[Chunk]:
    stmt = (
        select(Chunk)
        .where(
            Chunk.user_id == user_id,
            Chunk.material_id == material_id,
            Chunk.page_or_slide == page,
        )
        .order_by(Chunk.id.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())
