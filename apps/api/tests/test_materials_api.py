import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.integrations import llm
from api.integrations.storage import storage
from api.jobs.recovery import recover_unfinished_jobs
from api.models.material import Chunk, Material
from api.services import material_service
from tests.fixtures import (
    make_docx_zip_bytes,
    make_pdf_bytes,
    make_pptx_bytes,
    make_scanned_pdf_bytes,
)

EUI_DOMAIN = settings.eui_email_domain


async def _register_and_create_course(client: AsyncClient, prefix: str) -> str:
    reg = await client.post(
        "/auth/register",
        json={
            "full_name": "Materials Student",
            "email": f"{prefix}@{EUI_DOMAIN}",
            "password": "Password123",
            "password_confirm": "Password123",
        },
    )
    assert reg.status_code == 201

    course = await client.post(
        "/courses",
        json={"name": "Networks", "code": "NET 201"},
    )
    assert course.status_code == 201
    return course.json()["id"]


async def test_upload_pdf_and_pptx_index_chunks_and_stream_file(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    course_id = await _register_and_create_course(client, "mat1")

    pdf_bytes = make_pdf_bytes(["PDF Page 1 text", "PDF Page 2 text", "PDF Page 3 text"])
    pptx_bytes = make_pptx_bytes(
        ["Slide 1 intro", "Slide 2 architecture", "Slide 3 protocols", "Slide 4 summary"]
    )

    upload_resp = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[
            ("files[]", ("lecture1.pdf", pdf_bytes, "application/pdf")),
            (
                "files[]",
                (
                    "slides1.pptx",
                    pptx_bytes,
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                ),
            ),
        ],
    )
    assert upload_resp.status_code == 201
    results = upload_resp.json()["results"]
    assert len(results) == 2
    assert all(r["status"] == "accepted" for r in results)

    pdf_id = uuid.UUID(results[0]["material"]["id"])
    pptx_id = uuid.UUID(results[1]["material"]["id"])

    listed = await client.get(f"/materials?course_id={course_id}")
    assert listed.status_code == 200
    by_id = {uuid.UUID(m["id"]): m for m in listed.json()}
    assert by_id[pdf_id]["status"] == "indexed"
    assert by_id[pptx_id]["status"] == "indexed"

    # Verify PDF chunks carry page_or_slide 1, 2, 3 and 1536-dim embeddings
    pdf_chunks = list(
        (
            await db_session.execute(
                select(Chunk).where(Chunk.material_id == pdf_id).order_by(Chunk.page_or_slide.asc())
            )
        ).scalars()
    )
    assert [c.page_or_slide for c in pdf_chunks] == [1, 2, 3]
    assert len(pdf_chunks[0].embedding) == settings.embedding_dim

    # Verify PPTX chunks endpoint for slide 2
    chunks_resp = await client.get(f"/materials/{pptx_id}/chunks?page=2")
    assert chunks_resp.status_code == 200
    chunks_body = chunks_resp.json()
    assert chunks_body["page"] == 2
    assert len(chunks_body["chunks"]) == 1
    assert "Slide 2 architecture" in chunks_body["chunks"][0]["content"]

    # Verify GET /files/{id} streams inline PDF bytes
    file_resp = await client.get(f"/files/{pdf_id}")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"
    assert "inline" in file_resp.headers["content-disposition"]
    assert file_resp.content == pdf_bytes


async def test_upload_validation_415_413_duplicate_and_over_limit(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id = await _register_and_create_course(client, "mat2")

    # 415 for .docx-named or text content
    bad_type = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("notes.docx", make_docx_zip_bytes(), "application/octet-stream"))],
    )
    assert bad_type.status_code == 415
    assert bad_type.json()["detail"] == material_service.UNSUPPORTED_TYPE_MSG

    # Verify real production threshold is 50 MB, then test 413 with a smaller patched limit
    assert material_service.MAX_FILE_SIZE_BYTES == 50 * 1024 * 1024
    monkeypatch.setattr(material_service, "MAX_FILE_SIZE_BYTES", 512)
    big_pdf = make_pdf_bytes(["A" * 2000])
    assert len(big_pdf) > 512
    too_big = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("big.pdf", big_pdf, "application/pdf"))],
    )
    assert too_big.status_code == 413

    monkeypatch.setattr(material_service, "MAX_FILE_SIZE_BYTES", 50 * 1024 * 1024)

    # Duplicate upload in same course -> "Already uploaded"
    valid_pdf = make_pdf_bytes(["Unique slide content"])
    first = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("lec.pdf", valid_pdf, "application/pdf"))],
    )
    assert first.status_code == 201
    assert first.json()["results"][0]["status"] == "accepted"

    dup = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("lec-copy.pdf", valid_pdf, "application/pdf"))],
    )
    assert dup.status_code == 201
    assert dup.json()["results"][0]["status"] == "duplicate"
    assert dup.json()["results"][0]["reason"] == "Already uploaded"

    # Mixed batch: 1 valid PPTX + 1 invalid docx + 1 duplicate PDF
    pptx = make_pptx_bytes(["Batch slide 1"])
    mixed = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[
            ("files", ("ok.pptx", pptx, "application/vnd.openxmlformats-officedocument.presentationml.presentation")),
            ("files", ("bad.docx", b"not a pdf", "application/octet-stream")),
            ("files", ("dup.pdf", valid_pdf, "application/pdf")),
        ],
    )
    assert mixed.status_code == 201
    statuses = [r["status"] for r in mixed.json()["results"]]
    assert statuses == ["accepted", "rejected", "duplicate"]

    # >10 files -> 400
    eleven = [("files", (f"f{i}.pdf", make_pdf_bytes([f"P{i}"]), "application/pdf")) for i in range(11)]
    too_many = await client.post("/materials", data={"course_id": course_id}, files=eleven)
    assert too_many.status_code == 400


async def test_scanned_pdf_marks_failed_and_delete_cleans_storage(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    course_id = await _register_and_create_course(client, "mat3")

    scanned = make_scanned_pdf_bytes()
    resp = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("scan.pdf", scanned, "application/pdf"))],
    )
    assert resp.status_code == 201
    material_id = resp.json()["results"][0]["material"]["id"]

    listed = await client.get(f"/materials?course_id={course_id}")
    assert listed.status_code == 200
    item = listed.json()[0]
    assert item["status"] == "failed"
    assert item["error"] == material_service.NO_TEXT_ERROR

    # Upload a valid file, verify chunks + S3 object exist, then delete and verify cleanup
    valid = make_pdf_bytes(["Delete test page"])
    up2 = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("todel.pdf", valid, "application/pdf"))],
    )
    del_id = uuid.UUID(up2.json()["results"][0]["material"]["id"])
    row = (await db_session.execute(select(Material).where(Material.id == del_id))).scalar_one()
    object_key = row.object_key

    del_resp = await client.delete(f"/materials/{del_id}")
    assert del_resp.status_code == 200

    chunks_after = list(
        (await db_session.execute(select(Chunk).where(Chunk.material_id == del_id))).scalars()
    )
    assert chunks_after == []
    with pytest.raises(Exception):
        storage.get_object(object_key)

    # Clean check on scanned material ownership by switching users
    await client.post("/auth/logout")
    await _register_and_create_course(client, "mat3b")

    assert (await client.get(f"/materials?course_id={course_id}")).status_code == 404
    assert (await client.delete(f"/materials/{material_id}")).status_code == 404
    assert (await client.post(f"/materials/{material_id}/retry")).status_code == 404
    assert (await client.get(f"/files/{material_id}")).status_code == 404
    assert (await client.get(f"/materials/{material_id}/chunks?page=1")).status_code == 404


async def test_retry_and_startup_recovery(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id = await _register_and_create_course(client, "mat4")

    # Force embedding failure on first upload
    monkeypatch.setattr(material_service, "EMBED_RETRY_MIN_WAIT", 0.01)
    monkeypatch.setattr(material_service, "EMBED_RETRY_MAX_WAIT", 0.02)

    orig_get_embeddings = llm.get_embeddings

    class FailingEmbeddings:
        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            raise RuntimeError("Embedding provider down")

    monkeypatch.setattr(llm, "get_embeddings", lambda: FailingEmbeddings())

    pdf = make_pdf_bytes(["Recoverable page 1", "Recoverable page 2"])
    up = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("retry.pdf", pdf, "application/pdf"))],
    )
    assert up.status_code == 201
    mat_id = uuid.UUID(up.json()["results"][0]["material"]["id"])

    listed = await client.get(f"/materials?course_id={course_id}")
    assert listed.json()[0]["status"] == "failed"

    # Restore fake embeddings and call retry
    monkeypatch.setattr(llm, "get_embeddings", orig_get_embeddings)
    retry_resp = await client.post(f"/materials/{mat_id}/retry")
    assert retry_resp.status_code == 200

    after_retry = await client.get(f"/materials?course_id={course_id}")
    assert after_retry.json()[0]["status"] == "indexed"

    # Retrying an indexed material -> 400
    bad_retry = await client.post(f"/materials/{mat_id}/retry")
    assert bad_retry.status_code == 400

    # Simulate crash mid-processing: leave material in 'extracting' with a partial chunk
    mat = (await db_session.execute(select(Material).where(Material.id == mat_id))).scalar_one()
    mat.status = "extracting"
    partial_chunk = Chunk(
        material_id=mat.id,
        user_id=mat.user_id,
        course_id=mat.course_id,
        page_or_slide=99,
        content="partial",
        embedding=[0.0] * settings.embedding_dim,
    )
    db_session.add(partial_chunk)
    await db_session.commit()

    tasks = await recover_unfinished_jobs()
    assert len(tasks) == 1
    await tasks[0]

    db_session.expire_all()
    recovered_mat = (await db_session.execute(select(Material).where(Material.id == mat_id))).scalar_one()
    assert recovered_mat.status == "indexed"

    recovered_chunks = list(
        (
            await db_session.execute(
                select(Chunk).where(Chunk.material_id == mat_id).order_by(Chunk.page_or_slide.asc())
            )
        ).scalars()
    )
    assert [c.page_or_slide for c in recovered_chunks] == [1, 2]
