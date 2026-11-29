import asyncio
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
import logging
import math
from typing import Literal, TypeVar
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.core.config import settings
from api.core.errors import BadGatewayError
from api.integrations import llm
from api.models.material import Chunk, Material
from api.repositories import chunk_repository

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    material_id: uuid.UUID
    course_id: uuid.UUID
    filename: str
    mime: str
    page_or_slide: int
    content: str
    similarity: float | None = None


def _to_retrieved_chunk(
    chunk: Chunk,
    material: Material,
    similarity: float | None = None,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk.id,
        material_id=material.id,
        course_id=chunk.course_id,
        filename=material.filename,
        mime=material.mime,
        page_or_slide=chunk.page_or_slide,
        content=chunk.content,
        similarity=similarity,
    )


def _allocate_quotas(capacities: Sequence[int], total_budget: int) -> list[int]:
    n = len(capacities)
    if n == 0 or total_budget <= 0:
        return [0] * n

    allocated = [0] * n
    remaining = min(total_budget, sum(capacities))

    while remaining > 0:
        active = [i for i in range(n) if allocated[i] < capacities[i]]
        if not active:
            break
        base, extra = divmod(remaining, len(active))
        if base == 0:
            for i in active[:extra]:
                allocated[i] += 1
            break
        for i in active:
            add = min(capacities[i] - allocated[i], base)
            allocated[i] += add
            remaining -= add

    return allocated


def _select_evenly_spaced(items: Sequence[_T], count: int) -> list[_T]:
    if count <= 0 or not items:
        return []
    n = len(items)
    if count >= n:
        return list(items)
    if count == 1:
        return [items[0]]
    return [items[(i * (n - 1)) // (count - 1)] for i in range(count)]


async def search(
    db: AsyncSession,
    user_id: uuid.UUID,
    query: str,
    course_id: uuid.UUID,
    material_id: uuid.UUID | None = None,
    k: int = 6,
    similarity_threshold: float | None = None,
) -> list[RetrievedChunk]:
    """Retrieve top-k similar indexed chunks for a user's course or material."""
    if k <= 0:
        return []

    has_chunks = await chunk_repository.has_indexed_chunks(
        db,
        user_id=user_id,
        course_id=course_id,
        material_id=material_id,
    )
    if not has_chunks:
        return []

    threshold = (
        settings.retrieval_similarity_threshold
        if similarity_threshold is None
        else similarity_threshold
    )

    try:
        embeddings = llm.get_embeddings()
        query_vector = await asyncio.wait_for(
            run_in_threadpool(embeddings.embed_query, query),
            timeout=settings.llm_timeout_seconds,
        )
    except Exception as exc:
        logger.warning("Failed to embed retrieval query.", exc_info=True)
        raise BadGatewayError("Could not search your materials right now. Please try again.") from exc

    rows = await chunk_repository.search_similar(
        db,
        user_id=user_id,
        course_id=course_id,
        query_embedding=[float(x) for x in query_vector],
        material_id=material_id,
        k=k,
    )

    results: list[RetrievedChunk] = []
    for chunk, material, similarity in rows:
        if similarity is None or math.isnan(similarity) or similarity < threshold:
            continue
        results.append(_to_retrieved_chunk(chunk, material, similarity=similarity))
    return results


async def chunks_for(
    db: AsyncSession,
    user_id: uuid.UUID,
    material_ids: Sequence[uuid.UUID],
    mode: Literal["spread", "ordered"] = "spread",
    max_chunks: int = 24,
) -> list[RetrievedChunk]:
    """Select indexed chunks across materials in spread or ordered mode."""
    unique_ids = list(dict.fromkeys(material_ids))
    if not unique_ids:
        return []
    if mode == "spread" and max_chunks <= 0:
        return []

    rows = await chunk_repository.list_by_materials(
        db,
        user_id=user_id,
        material_ids=unique_ids,
    )
    if not rows:
        return []

    by_material: dict[uuid.UUID, list[tuple[Chunk, Material]]] = defaultdict(list)
    for chunk, material in rows:
        by_material[material.id].append((chunk, material))

    buckets = [by_material[mid] for mid in unique_ids if mid in by_material]
    if not buckets:
        return []

    if mode == "ordered":
        return [
            _to_retrieved_chunk(chunk, material)
            for bucket in buckets
            for chunk, material in bucket
        ]

    quotas = _allocate_quotas([len(bucket) for bucket in buckets], max_chunks)
    selected: list[RetrievedChunk] = []
    for bucket, quota in zip(buckets, quotas, strict=True):
        for chunk, material in _select_evenly_spaced(bucket, quota):
            selected.append(_to_retrieved_chunk(chunk, material))
    return selected
