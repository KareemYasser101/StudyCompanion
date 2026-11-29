from collections.abc import Sequence
import math
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.material import Chunk, Material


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


async def has_indexed_chunks(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    material_id: uuid.UUID | None = None,
) -> bool:
    stmt = (
        select(Chunk.id)
        .join(Material, Chunk.material_id == Material.id)
        .where(
            Chunk.user_id == user_id,
            Material.user_id == user_id,
            Chunk.course_id == course_id,
            Material.status == "indexed",
        )
        .limit(1)
    )
    if material_id is not None:
        stmt = stmt.where(Chunk.material_id == material_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none() is not None


async def search_similar(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    query_embedding: Sequence[float],
    material_id: uuid.UUID | None = None,
    k: int = 6,
) -> list[tuple[Chunk, Material, float]]:
    distance = Chunk.embedding.cosine_distance(list(query_embedding))
    similarity = (1.0 - distance).label("similarity")

    stmt = (
        select(Chunk, Material, similarity)
        .join(Material, Chunk.material_id == Material.id)
        .where(
            Chunk.user_id == user_id,
            Material.user_id == user_id,
            Chunk.course_id == course_id,
            Material.status == "indexed",
        )
    )
    if material_id is not None:
        stmt = stmt.where(Chunk.material_id == material_id)

    stmt = stmt.order_by(distance.asc()).limit(k)
    result = await db.execute(stmt)
    rows: list[tuple[Chunk, Material, float]] = []
    for chunk, material, sim in result.all():
        sim_value = float(sim) if sim is not None else math.nan
        rows.append((chunk, material, sim_value))
    return rows


async def list_by_materials(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    material_ids: Sequence[uuid.UUID],
) -> list[tuple[Chunk, Material]]:
    if not material_ids:
        return []
    stmt = (
        select(Chunk, Material)
        .join(Material, Chunk.material_id == Material.id)
        .where(
            Chunk.user_id == user_id,
            Material.user_id == user_id,
            Chunk.material_id.in_(list(material_ids)),
            Material.status == "indexed",
        )
        .order_by(Chunk.material_id.asc(), Chunk.page_or_slide.asc(), Chunk.id.asc())
    )
    result = await db.execute(stmt)
    return [(chunk, material) for chunk, material in result.all()]
