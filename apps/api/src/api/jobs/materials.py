import uuid

from api.core import db as core_db
from api.services import material_service


async def process_material(material_id: uuid.UUID) -> None:
    """Extract, chunk and embed one material in its own DB session."""
    async with core_db.async_session_factory() as db:
        await material_service.process_material(db, material_id)
