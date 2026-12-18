from datetime import UTC, datetime, timedelta
import json

from httpx import AsyncClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
import pytest

from api.integrations import llm
from api.services.flashcard_service import compute_sm2_schedule
from tests.fixtures import make_pptx_bytes


@pytest.mark.parametrize(
    ("rating", "ease", "interval", "reps", "exp_interval", "exp_reps", "exp_ease"),
    [
        ("again", 2.5, 6, 2, 0, 0, 2.3),
        ("again", 1.35, 1, 1, 0, 0, 1.3),  # ease floor 1.3
        ("hard", 2.5, 0, 0, 1, 1, 2.35),
        ("hard", 2.5, 10, 2, 12, 2, 2.35),
        ("good", 2.5, 0, 0, 1, 1, 2.5),
        ("good", 2.5, 1, 1, 6, 2, 2.5),
        ("good", 2.5, 6, 2, 15, 3, 2.5),
        ("easy", 2.5, 0, 0, 4, 1, 2.65),
        ("easy", 2.5, 4, 1, 10, 2, 2.65),
        ("easy", 2.5, 10, 2, 34, 3, 2.65),
    ],
)
def test_sm2_schedule_table(
    rating: str,
    ease: float,
    interval: int,
    reps: int,
    exp_interval: int,
    exp_reps: int,
    exp_ease: float,
) -> None:
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    result = compute_sm2_schedule(
        rating=rating,  # type: ignore[arg-type]
        ease=ease,
        interval_days=interval,
        repetitions=reps,
        now=now,
    )
    assert result.interval_days == exp_interval
    assert result.repetitions == exp_reps
    assert result.ease == pytest.approx(exp_ease, abs=1e-4)
    assert result.due_at == now + timedelta(days=exp_interval)


async def _setup_indexed_pptx(
    client: AsyncClient,
    *,
    email: str = "study.student@students.eui.edu.eg",
) -> tuple[str, str]:
    reg = await client.post(
        "/auth/register",
        json={
            "full_name": "Study Student",
            "email": email,
            "password": "Password123!",
            "password_confirm": "Password123!",
        },
    )
    assert reg.status_code == 201

    course = await client.post("/courses", json={"name": "Database Systems", "code": "CSE 305"})
    course_id = course.json()["id"]

    pptx = make_pptx_bytes(
        [
            "Slide 1: Relational databases store data in tables with primary and foreign keys.",
            "Slide 2: Third Normal Form (3NF) eliminates transitive dependencies on non-key attributes.",
            "Slide 3: B+ trees provide balanced O(log n) search and sequential range scans.",
        ]
    )
    up = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("db_lecture.pptx", pptx, "application/vnd.openxmlformats-officedocument.presentationml.presentation"))],
    )
    assert up.status_code == 201
    material_id = up.json()["results"][0]["material"]["id"]
    return course_id, material_id


async def test_flashcards_generate_dedup_edit_review_and_delete(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id, material_id = await _setup_indexed_pptx(client)

    cards_json = json.dumps(
        {
            "cards": [
                {
                    "front": "What does 3NF eliminate?",
                    "back": "Transitive dependencies on non-key attributes.",
                    "topic": "Normalization",
                    "source_label": "S2",
                },
                {
                    "front": "What is the search complexity of a B+ tree?",
                    "back": "O(log n) with efficient range scans.",
                    "topic": "Indexing",
                    "source_label": "S3",
                },
                {
                    "front": "What links rows across relational tables?",
                    "back": "Primary and foreign keys.",
                    "topic": "Relational Model",
                    "source_label": "S1",
                },
            ]
        }
    )

    monkeypatch.setattr(
        llm,
        "get_chat_model",
        lambda **_: FakeListChatModel(responses=[cards_json, cards_json]),
    )

    gen1 = await client.post(
        "/flashcards/generate",
        json={"course_id": course_id, "material_ids": [material_id], "count": 5},
    )
    assert gen1.status_code == 200
    body1 = gen1.json()
    assert body1["created_count"] == 3
    assert body1["skipped_duplicates"] == 0

    # All newly generated cards are due immediately
    due_res = await client.get(f"/flashcards/due?course_id={course_id}")
    assert due_res.status_code == 200
    assert len(due_res.json()) == 3

    # Re-generating the exact same cards skips all duplicates
    gen2 = await client.post(
        "/flashcards/generate",
        json={"course_id": course_id, "material_ids": [material_id], "count": 5},
    )
    assert gen2.status_code == 200
    body2 = gen2.json()
    assert body2["created_count"] == 0
    assert body2["skipped_duplicates"] == 3
    assert body2["message"] == "No new cards"

    card_id = body1["cards"][0]["id"]
    card2_id = body1["cards"][1]["id"]

    # Edit a card
    edit_res = await client.patch(
        f"/flashcards/{card_id}",
        json={"back": "Updated: eliminates transitive functional dependencies."},
    )
    assert edit_res.status_code == 200
    assert "Updated:" in edit_res.json()["back"]

    # Review card 1 as "again" -> stays due immediately (interval 0)
    again_res = await client.post(f"/flashcards/{card_id}/review", json={"rating": "again"})
    assert again_res.status_code == 200
    assert again_res.json()["interval_days"] == 0
    assert again_res.json()["repetitions"] == 0

    # Review card 2 as "easy" -> scheduled 4 days out (no longer in due queue)
    easy_res = await client.post(f"/flashcards/{card2_id}/review", json={"rating": "easy"})
    assert easy_res.status_code == 200
    assert easy_res.json()["interval_days"] == 4
    assert easy_res.json()["repetitions"] == 1

    due_after = await client.get(f"/flashcards/due?course_id={course_id}")
    due_ids = {c["id"] for c in due_after.json()}
    assert card_id in due_ids
    assert card2_id not in due_ids

    # Delete card 1
    del_res = await client.delete(f"/flashcards/{card_id}")
    assert del_res.status_code == 200
    assert (await client.delete(f"/flashcards/{card_id}")).status_code == 404


async def test_summary_generate_caching_and_markdown_export(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, material_id = await _setup_indexed_pptx(
        client, email="summary.student@students.eui.edu.eg"
    )

    summary_json = json.dumps(
        {
            "title": "Database Systems: Normalization & Indexing",
            "overview": "Covers relational keys, 3NF normalization, and B+ tree indexing.",
            "sections": [
                {
                    "heading": "Relational Foundations & 3NF",
                    "slide_range": "Slides 1–2",
                    "key_points": [
                        "Tables connect via primary and foreign keys.",
                        "3NF removes transitive dependencies.",
                    ],
                },
                {
                    "heading": "B+ Tree Indexing",
                    "slide_range": "Slide 3",
                    "key_points": ["Balanced O(log n) search and range queries."],
                },
            ],
            "definitions": [
                {
                    "term": "Third Normal Form (3NF)",
                    "definition": "A normal form that removes transitive dependencies on non-key attributes.",
                    "slide_range": "Slide 2",
                }
            ],
            "examples": [
                {
                    "title": "Range Scan with B+ Tree",
                    "description": "Leaf pointers allow sequential scanning after an O(log n) lookup.",
                    "slide_range": "Slide 3",
                }
            ],
        }
    )

    call_count = 0

    def _counting_chat_model(**_kwargs: object) -> FakeListChatModel:
        nonlocal call_count
        call_count += 1
        return FakeListChatModel(responses=[summary_json])

    monkeypatch.setattr(llm, "get_chat_model", _counting_chat_model)

    first = await client.post("/summaries/generate", json={"material_id": material_id})
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["cached"] is False
    assert call_count == 1
    assert first_body["content"]["sections"][0]["slide_range"] == "Slides 1–2"

    # Second open MUST hit cache and NOT call the LLM again or deduct quota
    second = await client.post("/summaries/generate", json={"material_id": material_id})
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["cached"] is True
    assert second_body["id"] == first_body["id"]
    assert call_count == 1

    quota = await client.get("/chat/quota")
    assert quota.json()["used"] == 1

    # Export as Markdown
    export_res = await client.get(f"/summaries/{first_body['id']}/export")
    assert export_res.status_code == 200
    assert export_res.headers["content-type"].startswith("text/markdown")
    assert ".md" in export_res.headers["content-disposition"]
    md = export_res.text
    assert "# Database Systems: Normalization & Indexing" in md
    assert "Slides 1–2" in md
    assert "Third Normal Form (3NF)" in md
    assert "Range Scan with B+ Tree" in md


async def test_summary_rejects_unindexed_foreign_and_over_quota(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.core.config import settings
    from tests.fixtures import make_scanned_pdf_bytes

    course_id, material_id = await _setup_indexed_pptx(
        client, email="summary.errors@students.eui.edu.eg"
    )

    calls = 0

    def _counting_chat_model(**_kwargs: object) -> FakeListChatModel:
        nonlocal calls
        calls += 1
        return FakeListChatModel(responses=["{}"])

    monkeypatch.setattr(llm, "get_chat_model", _counting_chat_model)

    # A scanned PDF ends in "failed", so it cannot be summarised
    scanned = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("scan.pdf", make_scanned_pdf_bytes(), "application/pdf"))],
    )
    failed_id = scanned.json()["results"][0]["material"]["id"]
    not_indexed = await client.post("/summaries/generate", json={"material_id": failed_id})
    assert not_indexed.status_code == 400
    assert "finish indexing" in not_indexed.json()["detail"]

    # Unknown summary id cannot be exported
    missing = await client.get("/summaries/00000000-0000-0000-0000-000000000000/export")
    assert missing.status_code == 404

    # Daily quota used up -> 429 before the LLM is called
    monkeypatch.setattr(settings, "ai_daily_quota", 0)
    over_quota = await client.post("/summaries/generate", json={"material_id": material_id})
    assert over_quota.status_code == 429
    assert "daily limit reached" in over_quota.json()["detail"].lower()
    assert calls == 0

    # Another student cannot summarise this material
    monkeypatch.setattr(settings, "ai_daily_quota", 50)
    await client.post("/auth/logout")
    await client.post(
        "/auth/register",
        json={
            "full_name": "Other Student",
            "email": "summary.other@students.eui.edu.eg",
            "password": "Password123!",
            "password_confirm": "Password123!",
        },
    )
    foreign = await client.post("/summaries/generate", json={"material_id": material_id})
    assert foreign.status_code == 404
    assert calls == 0
