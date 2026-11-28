import logging
import uuid

logger = logging.getLogger(__name__)


async def process_material(material_id: uuid.UUID) -> None:
    """Extract, chunk and embed one material (implemented in P1).

    CPU-heavy parsing must run in a thread (``starlette.concurrency.run_in_threadpool``)
    so it does not block the event loop.
    """
    logger.info("Stub job process_material received material_id=%s", material_id)
