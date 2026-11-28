from collections.abc import Sequence
from typing import Any, Literal
import uuid


async def search(
    user_id: uuid.UUID,
    query: str,
    course_id: uuid.UUID,
    material_id: uuid.UUID | None = None,
    k: int = 6,
) -> list[dict[str, Any]]:
    """Retrieve top-k similar chunks for a user's course (implemented in P2)."""
    raise NotImplementedError("retrieval_service.search is implemented in Phase P2.")


async def chunks_for(
    material_ids: Sequence[uuid.UUID],
    mode: Literal["spread", "ordered"] = "spread",
) -> list[dict[str, Any]]:
    """Select chunks across materials in spread or ordered mode (implemented in P2)."""
    raise NotImplementedError("retrieval_service.chunks_for is implemented in Phase P2.")
