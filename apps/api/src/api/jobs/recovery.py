import asyncio
import logging

from api.core import db as core_db
from api.jobs.materials import process_material
from api.services import canvas_service, material_service

logger = logging.getLogger(__name__)

_recovery_tasks: set[asyncio.Task[None]] = set()


async def recover_unfinished_jobs() -> list[asyncio.Task[None]]:
    """Re-run materials left non-final and mark interrupted Canvas imports failed on startup."""
    async with core_db.async_session_factory() as db:
        material_ids = await material_service.prepare_unfinished_materials_for_recovery(db)
        failed_imports = await canvas_service.mark_interrupted_imports_failed(db)

    if failed_imports:
        logger.info("Background job recovery: marked %d interrupted Canvas import(s) as failed.", failed_imports)

    if not material_ids:
        logger.info("Background job recovery: no unfinished materials found.")
        return []

    tasks: list[asyncio.Task[None]] = []
    for material_id in material_ids:
        task = asyncio.create_task(process_material(material_id))
        _recovery_tasks.add(task)
        task.add_done_callback(_recovery_tasks.discard)
        tasks.append(task)

    logger.info("Background job recovery: rescheduled %d unfinished material(s).", len(tasks))
    return tasks
