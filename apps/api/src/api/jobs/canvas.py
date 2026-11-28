import logging
import uuid

logger = logging.getLogger(__name__)


async def import_canvas(user_id: uuid.UUID) -> None:
    """Import the student's Canvas courses, files and deadlines (implemented in P5)."""
    logger.info("Stub job import_canvas received user_id=%s", user_id)
