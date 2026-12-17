from datetime import datetime
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.user import CanvasConnection


async def get_by_user_id(db: AsyncSession, user_id: uuid.UUID) -> CanvasConnection | None:
    result = await db.execute(
        select(CanvasConnection).where(CanvasConnection.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def upsert(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    token_encrypted: str,
    canvas_user_id: str,
    canvas_name: str,
    token_status: str = "valid",
    import_status: str = "idle",
) -> CanvasConnection:
    existing = await get_by_user_id(db, user_id)
    if existing is None:
        conn = CanvasConnection(
            user_id=user_id,
            token_encrypted=token_encrypted,
            canvas_user_id=canvas_user_id,
            canvas_name=canvas_name,
            token_status=token_status,
            import_status=import_status,
        )
        db.add(conn)
    else:
        existing.token_encrypted = token_encrypted
        existing.canvas_user_id = canvas_user_id
        existing.canvas_name = canvas_name
        existing.token_status = token_status
        existing.import_status = import_status
        conn = existing

    await db.commit()
    await db.refresh(conn)
    return conn


async def update_status(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    token_status: str | None = None,
    import_status: str | None = None,
    last_import_at: datetime | None = None,
) -> CanvasConnection | None:
    conn = await get_by_user_id(db, user_id)
    if conn is None:
        return None
    if token_status is not None:
        conn.token_status = token_status
    if import_status is not None:
        conn.import_status = import_status
    if last_import_at is not None:
        conn.last_import_at = last_import_at
    await db.commit()
    await db.refresh(conn)
    return conn


async def mark_running_imports_failed(db: AsyncSession) -> int:
    stmt = (
        update(CanvasConnection)
        .where(CanvasConnection.import_status == "running")
        .values(import_status="failed")
    )
    result = await db.execute(stmt)
    await db.commit()
    return int(result.rowcount or 0)


async def delete_by_user_id(db: AsyncSession, user_id: uuid.UUID) -> bool:
    conn = await get_by_user_id(db, user_id)
    if conn is None:
        return False
    await db.delete(conn)
    await db.commit()
    return True
