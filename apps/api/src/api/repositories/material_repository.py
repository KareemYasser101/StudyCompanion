from datetime import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.material import Material


async def list_by_course(
    db: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
) -> list[Material]:
    stmt = (
        select(Material)
        .where(Material.user_id == user_id, Material.course_id == course_id)
        .order_by(Material.created_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_id: uuid.UUID,
) -> Material | None:
    stmt = select(Material).where(Material.id == material_id, Material.user_id == user_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_by_id_internal(db: AsyncSession, material_id: uuid.UUID) -> Material | None:
    """Fetch a material by ID for background worker processing without user request context."""
    stmt = select(Material).where(Material.id == material_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_by_course_and_sha256(
    db: AsyncSession,
    course_id: uuid.UUID,
    sha256: str,
) -> Material | None:
    stmt = select(Material).where(Material.course_id == course_id, Material.sha256 == sha256)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_by_course_and_canvas_file_id(
    db: AsyncSession,
    course_id: uuid.UUID,
    canvas_file_id: str,
) -> Material | None:
    stmt = select(Material).where(
        Material.course_id == course_id,
        Material.canvas_file_id == canvas_file_id,
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def list_unfinished(db: AsyncSession) -> list[Material]:
    stmt = select(Material).where(Material.status.in_(("pending", "extracting", "embedding")))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def create(
    db: AsyncSession,
    *,
    material_id: uuid.UUID,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    source: str,
    filename: str,
    mime: str,
    object_key: str,
    size_bytes: int,
    sha256: str,
    status: str = "pending",
    canvas_file_id: str | None = None,
    canvas_updated_at: datetime | None = None,
) -> Material:
    material = Material(
        id=material_id,
        user_id=user_id,
        course_id=course_id,
        source=source,
        canvas_file_id=canvas_file_id,
        canvas_updated_at=canvas_updated_at,
        filename=filename,
        mime=mime,
        object_key=object_key,
        size_bytes=size_bytes,
        sha256=sha256,
        status=status,
    )
    db.add(material)
    await db.commit()
    await db.refresh(material)
    return material


async def update_canvas_material(
    db: AsyncSession,
    material: Material,
    *,
    filename: str,
    mime: str,
    object_key: str,
    size_bytes: int,
    sha256: str,
    canvas_updated_at: datetime | None,
) -> Material:
    material.filename = filename
    material.mime = mime
    material.object_key = object_key
    material.size_bytes = size_bytes
    material.sha256 = sha256
    material.canvas_updated_at = canvas_updated_at
    material.status = "pending"
    material.error = None
    await db.commit()
    await db.refresh(material)
    return material


async def update_status(
    db: AsyncSession,
    material_id: uuid.UUID,
    *,
    status: str,
    error: str | None = None,
) -> Material | None:
    material = await get_by_id_internal(db, material_id)
    if material is None:
        return None
    material.status = status
    material.error = error
    await db.commit()
    return material


async def delete(db: AsyncSession, material: Material) -> None:
    await db.delete(material)
    await db.commit()
