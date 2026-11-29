import math
import uuid

from langchain_core.embeddings import Embeddings
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.integrations import llm
from api.models.course import Course
from api.models.material import Chunk, Material
from api.models.user import User
from api.services import retrieval_service

DIM = settings.embedding_dim


def _unit_vec(index: int, weight_other: float = 0.0, other_index: int = 1) -> list[float]:
    vec = [0.0] * DIM
    vec[index] = 1.0
    if weight_other:
        vec[other_index] = weight_other
        norm = math.sqrt(sum(x * x for x in vec))
        vec = [x / norm for x in vec]
    return vec


class _FixedEmbeddings(Embeddings):
    def __init__(self, vector: list[float]) -> None:
        self._vector = vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector


async def _seed_user_course(
    db_session: AsyncSession,
    email: str,
    course_name: str,
) -> tuple[User, Course]:
    user = User(
        full_name="Test Student",
        email=email,
        password_hash="not-checked-here",
    )
    db_session.add(user)
    await db_session.flush()

    course = Course(
        user_id=user.id,
        source="manual",
        name=course_name,
        code="CS101",
    )
    db_session.add(course)
    await db_session.flush()
    return user, course


async def _add_material(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    *,
    filename: str,
    status: str = "indexed",
) -> Material:
    mat_id = uuid.uuid4()
    material = Material(
        id=mat_id,
        user_id=user_id,
        course_id=course_id,
        source="upload",
        filename=filename,
        mime="application/pdf",
        object_key=f"{user_id}/{mat_id}/{filename}",
        size_bytes=128,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status=status,
    )
    db_session.add(material)
    await db_session.flush()
    return material


async def _add_chunk(
    db_session: AsyncSession,
    material: Material,
    *,
    page: int,
    content: str,
    embedding: list[float],
) -> Chunk:
    chunk = Chunk(
        material_id=material.id,
        user_id=material.user_id,
        course_id=material.course_id,
        page_or_slide=page,
        content=content,
        embedding=embedding,
    )
    db_session.add(chunk)
    await db_session.flush()
    return chunk


async def test_search_orders_by_cosine_filters_threshold_nan_and_status(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user, course = await _seed_user_course(db_session, f"ret1@{settings.eui_email_domain}", "OS")
    indexed_mat = await _add_material(
        db_session, user.id, course.id, filename="os_ch1.pdf", status="indexed"
    )
    pending_mat = await _add_material(
        db_session, user.id, course.id, filename="os_pending.pdf", status="embedding"
    )

    # Query vector points along dim 0
    await _add_chunk(
        db_session, indexed_mat, page=1, content="Exact match", embedding=_unit_vec(0)
    )
    await _add_chunk(
        db_session,
        indexed_mat,
        page=2,
        content="Partial match",
        embedding=_unit_vec(0, weight_other=0.7, other_index=1),
    )
    await _add_chunk(
        db_session, indexed_mat, page=3, content="Orthogonal match", embedding=_unit_vec(2)
    )
    await _add_chunk(
        db_session, indexed_mat, page=4, content="Zero vector", embedding=[0.0] * DIM
    )
    await _add_chunk(
        db_session, pending_mat, page=1, content="Unindexed exact match", embedding=_unit_vec(0)
    )
    await db_session.commit()

    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _FixedEmbeddings(_unit_vec(0)))

    results = await retrieval_service.search(
        db_session,
        user_id=user.id,
        query="What is an OS?",
        course_id=course.id,
        k=6,
        similarity_threshold=0.5,
    )
    assert [r.content for r in results] == ["Exact match", "Partial match"]
    assert results[0].similarity is not None and results[0].similarity > results[1].similarity
    assert all(not math.isnan(r.similarity or 0.0) for r in results)

    # Limiting k=1 keeps only top match
    top_one = await retrieval_service.search(
        db_session,
        user_id=user.id,
        query="What is an OS?",
        course_id=course.id,
        k=1,
        similarity_threshold=0.5,
    )
    assert [r.content for r in top_one] == ["Exact match"]

    # High threshold returns empty list
    none_found = await retrieval_service.search(
        db_session,
        user_id=user.id,
        query="What is an OS?",
        course_id=course.id,
        k=6,
        similarity_threshold=0.9999,
    )
    # Wait: Exact match has similarity 1.0; orthogonal query returns []
    assert len(none_found) == 1
    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _FixedEmbeddings(_unit_vec(9)))
    miss = await retrieval_service.search(
        db_session,
        user_id=user.id,
        query="Unrelated topic",
        course_id=course.id,
        k=6,
        similarity_threshold=0.3,
    )
    assert miss == []


async def test_search_enforces_user_course_and_material_isolation(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_a, course_a1 = await _seed_user_course(
        db_session, f"usera@{settings.eui_email_domain}", "Course A1"
    )
    course_a2 = Course(user_id=user_a.id, source="manual", name="Course A2")
    db_session.add(course_a2)
    await db_session.flush()

    user_b, course_b = await _seed_user_course(
        db_session, f"userb@{settings.eui_email_domain}", "Course B"
    )

    mat_a1_1 = await _add_material(db_session, user_a.id, course_a1.id, filename="a1_one.pdf")
    mat_a1_2 = await _add_material(db_session, user_a.id, course_a1.id, filename="a1_two.pdf")
    mat_a2 = await _add_material(db_session, user_a.id, course_a2.id, filename="a2.pdf")
    mat_b = await _add_material(db_session, user_b.id, course_b.id, filename="b.pdf")

    vec = _unit_vec(0)
    await _add_chunk(db_session, mat_a1_1, page=1, content="Chunk A1-1", embedding=vec)
    await _add_chunk(db_session, mat_a1_2, page=1, content="Chunk A1-2", embedding=vec)
    await _add_chunk(db_session, mat_a2, page=1, content="Chunk A2", embedding=vec)
    await _add_chunk(db_session, mat_b, page=1, content="Chunk B", embedding=vec)
    await db_session.commit()

    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _FixedEmbeddings(vec))

    # Scoped to course A1 returns only A1 chunks
    course_hits = await retrieval_service.search(
        db_session,
        user_id=user_a.id,
        query="test",
        course_id=course_a1.id,
    )
    assert {r.content for r in course_hits} == {"Chunk A1-1", "Chunk A1-2"}

    # Scoped to single file mat_a1_2 returns only mat_a1_2
    file_hits = await retrieval_service.search(
        db_session,
        user_id=user_a.id,
        query="test",
        course_id=course_a1.id,
        material_id=mat_a1_2.id,
    )
    assert [r.content for r in file_hits] == ["Chunk A1-2"]

    # User B querying User A's course gets nothing and doesn't even invoke embeddings
    def _fail_embed(**_: object) -> Embeddings:
        raise AssertionError("Embeddings should not be called when scope has no indexed chunks")

    monkeypatch.setattr(llm, "get_embeddings", _fail_embed)
    cross_user = await retrieval_service.search(
        db_session,
        user_id=user_b.id,
        query="test",
        course_id=course_a1.id,
    )
    assert cross_user == []


async def test_chunks_for_ordered_and_spread_modes(db_session: AsyncSession) -> None:
    user_a, course_a = await _seed_user_course(
        db_session, f"chunks_a@{settings.eui_email_domain}", "Algorithms"
    )
    user_b, course_b = await _seed_user_course(
        db_session, f"chunks_b@{settings.eui_email_domain}", "Other"
    )

    mat_small = await _add_material(db_session, user_a.id, course_a.id, filename="small.pdf")
    mat_large = await _add_material(db_session, user_a.id, course_a.id, filename="large.pdf")
    mat_other_user = await _add_material(db_session, user_b.id, course_b.id, filename="secret.pdf")

    vec = _unit_vec(0)
    await _add_chunk(db_session, mat_small, page=2, content="S-p2", embedding=vec)
    await _add_chunk(db_session, mat_small, page=1, content="S-p1", embedding=vec)
    for page in range(1, 11):
        await _add_chunk(db_session, mat_large, page=page, content=f"L-p{page}", embedding=vec)
    await _add_chunk(db_session, mat_other_user, page=1, content="Other-p1", embedding=vec)
    await db_session.commit()

    # Ordered mode preserves caller material order, sorts by page_or_slide ASC, filters out other user
    ordered = await retrieval_service.chunks_for(
        db_session,
        user_id=user_a.id,
        material_ids=[mat_small.id, mat_other_user.id, mat_large.id],
        mode="ordered",
    )
    assert [c.content for c in ordered] == [
        "S-p1",
        "S-p2",
        *(f"L-p{p}" for p in range(1, 11)),
    ]

    # Spread mode distributes max_chunks=6 across small (2 chunks -> keeps 2) and large (gets remaining 4)
    spread = await retrieval_service.chunks_for(
        db_session,
        user_id=user_a.id,
        material_ids=[mat_small.id, mat_large.id],
        mode="spread",
        max_chunks=6,
    )
    assert len(spread) == 6
    small_pages = [c.page_or_slide for c in spread if c.material_id == mat_small.id]
    large_pages = [c.page_or_slide for c in spread if c.material_id == mat_large.id]
    assert small_pages == [1, 2]
    assert len(large_pages) == 4
    assert large_pages[0] == 1
    assert large_pages[-1] == 10
    assert large_pages == sorted(large_pages)
