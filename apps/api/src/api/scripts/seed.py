"""Database seeding script with Phase P5 --canvas-fixture support.

Usage:
    uv run --package api python -m api.scripts.seed --canvas-fixture
    uv run --package api python -m api.scripts.seed --canvas-fixture --email demo@students.eui.edu.eg
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime, timedelta
import hashlib
import io
import uuid

import pymupdf
from pptx import Presentation
from pptx.util import Inches
from starlette.concurrency import run_in_threadpool

from api.core import db as core_db
from api.core import security
from api.core.config import settings
from api.integrations import parsers
from api.integrations.storage import ensure_bucket, storage
from api.repositories import (
    canvas_repository,
    course_repository,
    deadline_repository,
    material_repository,
    user_repository,
)
from api.services import material_service


def _build_sample_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((64, 72), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def _build_sample_pptx(slides: list[tuple[str, str]]) -> bytes:
    prs = Presentation()
    blank = prs.slide_layouts[6]
    for title, body in slides:
        slide = prs.slides.add_slide(blank)
        box = slide.shapes.add_textbox(Inches(0.8), Inches(0.8), Inches(8.0), Inches(5.0))
        box.text_frame.text = f"{title}\n\n{body}"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _canvas_fixture_data() -> list[dict]:
    now = datetime.now(UTC)
    return [
        {
            "canvas_id": "canvas-cse321",
            "name": "Software Engineering",
            "code": "CSE 321",
            "deadlines": [
                {
                    "canvas_id": "assign-d4",
                    "kind": "assignment",
                    "title": "Deliverable 04: Architecture, Design & Retrospective",
                    "due_at": now + timedelta(days=2),
                },
                {
                    "canvas_id": "quiz-arch",
                    "kind": "quiz",
                    "title": "Quiz 3: Architectural Patterns & UML",
                    "due_at": now + timedelta(days=5),
                },
            ],
            "files": [
                {
                    "canvas_file_id": "file-se-arch",
                    "filename": "Lecture_06_Software_Architecture.pdf",
                    "kind": "pdf",
                    "data": _build_sample_pdf(
                        [
                            "Software Architecture Fundamentals\n\n"
                            "A layered architecture separates presentation, application services, data access, "
                            "and external integration adapters so each layer depends only on the layer directly below it.",
                            "Architectural Quality Attributes\n\n"
                            "Modifiability, testability, and security are improved by isolating external APIs "
                            "behind adapter interfaces and enforcing authentication and quota checks at the API boundary.",
                            "RAG and Vector Indexing in Practice\n\n"
                            "Retrieval-Augmented Generation splits lecture documents into overlapping chunks, "
                            "embeds each chunk into vector space, and retrieves top-k cosine neighbors via pgvector HNSW.",
                        ]
                    ),
                },
            ],
        },
        {
            "canvas_id": "canvas-cse312",
            "name": "Operating Systems",
            "code": "CSE 312",
            "deadlines": [
                {
                    "canvas_id": "assign-sched",
                    "kind": "assignment",
                    "title": "Lab 4: CPU Scheduling Simulator",
                    "due_at": now + timedelta(days=4),
                },
                {
                    "canvas_id": "quiz-vm",
                    "kind": "quiz",
                    "title": "Quiz 4: Virtual Memory & Paging",
                    "due_at": now + timedelta(days=9),
                },
            ],
            "files": [
                {
                    "canvas_file_id": "file-os-vm",
                    "filename": "Week_07_Virtual_Memory.pptx",
                    "kind": "pptx",
                    "data": _build_sample_pptx(
                        [
                            (
                                "Virtual Memory Overview",
                                "Virtual memory decouples logical process addresses from physical RAM frames "
                                "using page tables and a Translation Lookaside Buffer (TLB).",
                            ),
                            (
                                "Page Replacement Policies",
                                "Least Recently Used (LRU) evicts the page unused for the longest time, "
                                "approximating Belady's optimal algorithm while avoiding Belady's anomaly.",
                            ),
                            (
                                "Thrashing and Working Sets",
                                "Thrashing occurs when processes spend more time paging than executing. "
                                "Tracking each process's working set prevents excessive page faults.",
                            ),
                        ]
                    ),
                },
            ],
        },
    ]


async def seed_canvas_fixture(
    *,
    email: str = "demo@students.eui.edu.eg",
    full_name: str = "Demo EUI Student",
    password: str = "StudyPass123!",
) -> None:
    ensure_bucket()
    now = datetime.now(UTC)

    async with core_db.async_session_factory() as db:
        user = await user_repository.get_by_email(db, email.lower())
        if user is None:
            user = await user_repository.create(
                db,
                full_name=full_name,
                email=email.lower(),
                password_hash=security.hash_password(password),
            )
            print(f"Created demo user: {email} / {password}")
        else:
            print(f"Using existing user: {email}")

        # Record a synthetic encrypted Canvas fixture connection if FERNET_KEY is set
        encrypted_placeholder = (
            security.encrypt_token("canvas-fixture-demo-token")
            if settings.fernet_key
            else "fixture-placeholder"
        )
        await canvas_repository.upsert(
            db,
            user_id=user.id,
            token_encrypted=encrypted_placeholder,
            canvas_user_id="fixture-student-1",
            canvas_name=full_name,
            token_status="valid",
            import_status="complete",
        )
        await canvas_repository.update_status(db, user.id, last_import_at=now)

        for cdata in _canvas_fixture_data():
            course = await course_repository.upsert_canvas_course(
                db,
                user_id=user.id,
                canvas_id=cdata["canvas_id"],
                name=cdata["name"],
                code=cdata["code"],
            )
            for d in cdata["deadlines"]:
                await deadline_repository.upsert_deadline(
                    db,
                    course_id=course.id,
                    canvas_id=d["canvas_id"],
                    kind=d["kind"],
                    title=d["title"],
                    due_at=d["due_at"],
                )

            for f in cdata["files"]:
                existing = await material_repository.get_by_course_and_canvas_file_id(
                    db, course.id, f["canvas_file_id"]
                )
                if existing is not None and existing.status == "indexed":
                    continue
                data = f["data"]
                digest = hashlib.sha256(data).hexdigest()
                if await material_repository.get_by_course_and_sha256(db, course.id, digest):
                    continue
                material_id = uuid.uuid4()
                mime = parsers.kind_to_mime(f["kind"])
                object_key = f"{user.id}/{material_id}/{f['filename']}"
                await run_in_threadpool(storage.put_object, object_key, data, mime)
                mat = await material_repository.create(
                    db,
                    material_id=material_id,
                    user_id=user.id,
                    course_id=course.id,
                    source="canvas",
                    filename=f["filename"],
                    mime=mime,
                    object_key=object_key,
                    size_bytes=len(data),
                    sha256=digest,
                    status="pending",
                    canvas_file_id=f["canvas_file_id"],
                    canvas_updated_at=now,
                )
                await material_service.process_material(db, mat.id)

        print("Canvas fixture seeded successfully (2 courses, 4 deadlines, 2 indexed lecture files).")


def main() -> None:
    parser = argparse.ArgumentParser(description="StudyCompanion database seed utility")
    parser.add_argument(
        "--canvas-fixture",
        action="store_true",
        help="Load recorded Canvas courses, deadlines, and sample lecture files.",
    )
    parser.add_argument(
        "--email",
        default="demo@students.eui.edu.eg",
        help="Target EUI student email for seeded data.",
    )
    args = parser.parse_args()

    if args.canvas_fixture:
        asyncio.run(seed_canvas_fixture(email=args.email))
    else:
        print("Use --canvas-fixture to load Canvas fixture courses, deadlines, and indexed files.")


if __name__ == "__main__":
    main()
