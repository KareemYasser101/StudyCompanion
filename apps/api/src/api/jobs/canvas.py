import logging
import uuid

from api.core import db as core_db
from api.services import canvas_service

logger = logging.getLogger(__name__)


async def import_canvas(user_id: uuid.UUID) -> None:
    """Background task wrapper that opens its own DB session and runs Canvas import."""
    logger.info("Starting background import_canvas for user_id=%s", user_id)
    async with core_db.async_session_factory() as db:
        await canvas_service.import_canvas(db, user_id)
