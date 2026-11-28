import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.repositories import canvas_repository
from api.schemas.canvas import CanvasStatusOut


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
