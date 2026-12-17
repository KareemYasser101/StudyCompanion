import json
import uuid

from httpx import AsyncClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.integrations import llm
from api.models.quiz import Quiz
from api.services import quiz_service
from tests.fixtures import make_pdf_bytes


async def _register_and_seed_indexed_material(
    client: AsyncClient,
    *,
    email: str = "quiz.student@students.eui.edu.eg",
) -> tuple[str, str]:
    reg = await client.post(
        "/auth/register",
        json={
            "full_name": "Quiz Student",
            "email": email,
            "password": "Password123!",
            "password_confirm": "Password123!",
        },
    )
    assert reg.status_code == 201

    course_res = await client.post(
        "/courses",
        json={"name": "Operating Systems", "code": "CSE 312"},
    )
    assert course_res.status_code == 201
    course_id = course_res.json()["id"]

    pdf_bytes = make_pdf_bytes(
        [
            "Page 1: Virtual memory maps logical addresses to physical frames using page tables and a TLB.",
            "Page 2: LRU page replacement evicts the least recently used page and avoids Belady's anomaly.",
            "Page 3: Thrashing occurs when a system spends most of its time servicing page faults.",
        ]
    )
    upload_res = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("os_vm.pdf", pdf_bytes, "application/pdf"))],
    )
    assert upload_res.status_code == 201
    material_id = upload_res.json()["results"][0]["material"]["id"]

    # Confirm indexed
    mat_list = await client.get(f"/materials?course_id={course_id}")
    assert mat_list.status_code == 200
    assert mat_list.json()[0]["status"] == "indexed"
    return course_id, material_id


def _sample_quiz_json(count: int = 6) -> str:
    questions = []
    topics = ["Virtual Memory", "Paging", "Scheduling"]
    for i in range(count):
        topic = topics[i % len(topics)]
        if i % 2 == 0:
            questions.append(
                {
                    "type": "mcq",
                    "question": f"MCQ Question {i + 1} about {topic}?",
                    "options": ["Option A", "Option B", "Option C", "Option D"],
                    "answer": "Option B",
                    "explanation": f"Option B is supported by the lecture notes on {topic}.",
                    "topic": topic,
                    "source_label": "S1",
                }
            )
        else:
            questions.append(
                {
                    "type": "tf",
                    "question": f"True/False statement {i + 1} about {topic}.",
                    "options": ["True", "False"],
                    "answer": "True",
                    "explanation": f"The lecture confirms statement {i + 1}.",
                    "topic": topic,
                    "source_label": "S1",
                }
            )
    return json.dumps({"title": "OS Virtual Memory Quiz", "questions": questions})


def test_question_validation_and_weak_topics_unit() -> None:
    catalog = {
        "S1": {
            "label": "S1",
            "material_id": str(uuid.uuid4()),
            "filename": "os.pdf",
            "mime": "application/pdf",
            "page_or_slide": 1,
        }
    }
    raw_items = [
        # Valid MCQ
        quiz_service._GeneratedQuizItem(
            type="mcq",
            question="What caches page table entries?",
            options=["TLB", "ALU", "DMA", "IRQ"],
            answer="tlb",
            explanation="The TLB caches recent translations.",
            topic="Virtual Memory",
            source_label="[S1]",
        ),
        # Invalid MCQ: only 3 options
        quiz_service._GeneratedQuizItem(
            type="mcq",
            question="Broken MCQ?",
            options=["A", "B", "C"],
            answer="A",
            explanation="Missing option.",
            topic="Broken",
            source_label="S1",
        ),
        # Invalid MCQ: answer not in options
        quiz_service._GeneratedQuizItem(
            type="mcq",
            question="Mismatched MCQ?",
            options=["A", "B", "C", "D"],
            answer="Z",
            explanation="Not an option.",
            topic="Broken",
            source_label="S1",
        ),
        # Valid TF
        quiz_service._GeneratedQuizItem(
            type="tf",
            question="LRU suffers from Belady's anomaly.",
            options=["True", "False"],
            answer="false",
            explanation="LRU is a stack algorithm and avoids Belady's anomaly.",
            topic="Paging",
            source_label="S1",
        ),
    ]

    valid, errs = quiz_service.validate_and_normalize_questions(
        raw_items,
        requested_type="mixed",
        max_questions=10,
        catalog=catalog,
    )
    assert len(valid) == 2
    assert valid[0]["answer"] == "TLB"
    assert valid[1]["answer"] == "False"
    assert len(errs) == 2

    # Weak topic calculation: < 60% accuracy
    class _Q:
        def __init__(self, qid: uuid.UUID, topic: str) -> None:
            self.id = qid
            self.topic = topic

    q1, q2, q3, q4 = (
        _Q(uuid.uuid4(), "Virtual Memory"),
        _Q(uuid.uuid4(), "Virtual Memory"),
        _Q(uuid.uuid4(), "Paging"),
        _Q(uuid.uuid4(), "Paging"),
    )
    score, correct, weak = quiz_service.compute_score_and_weak_topics(
        [q1, q2, q3, q4],
        {q1.id: True, q2.id: True, q3.id: True, q4.id: False},
    )
    assert score == 75.0
    assert correct == 3
    assert weak == ["Paging"]


async def test_quiz_generate_take_grade_finish_retake_and_no_answer_leak(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id, material_id = await _register_and_seed_indexed_material(client)

    fake_model = FakeListChatModel(responses=[_sample_quiz_json(6)])
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: fake_model)

    gen_res = await client.post(
        "/quizzes/generate",
        json={
            "course_id": course_id,
            "material_ids": [material_id],
            "num_questions": 6,
            "question_type": "mixed",
            "difficulty": "medium",
        },
    )
    assert gen_res.status_code == 200
    body = gen_res.json()
    assert len(body["questions"]) == 6
    assert body["remaining_quota"] == 49

    # Answers & explanations must NEVER appear before submission
    for q in body["questions"]:
        assert "answer" not in q
        assert "explanation" not in q

    quiz_id = body["quiz_id"]
    attempt_id = body["attempt_id"]

    # GET /quizzes/{id} also must never expose answers
    detail_res = await client.get(f"/quizzes/{quiz_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    for q in detail["questions"]:
        assert "answer" not in q
        assert "explanation" not in q

    # Answer all 6 questions: make "Virtual Memory" 100% right, "Paging" 0% right, "Scheduling" 100% right
    for q in body["questions"]:
        if q["topic"] == "Paging":
            chosen = "Option A" if q["type"] == "mcq" else "False"
        else:
            chosen = "Option B" if q["type"] == "mcq" else "True"

        ans_res = await client.post(
            f"/attempts/{attempt_id}/answers",
            json={"question_id": q["id"], "answer": chosen},
        )
        assert ans_res.status_code == 200
        ans_body = ans_res.json()
        assert ans_body["is_correct"] is (q["topic"] != "Paging")
        assert ans_body["explanation"]
        assert ans_body["source"]["material_id"] == material_id

    finish_res = await client.post(f"/attempts/{attempt_id}/finish")
    assert finish_res.status_code == 200
    finished = finish_res.json()
    assert finished["correct_count"] == 4
    assert finished["total_questions"] == 6
    assert finished["score"] == pytest.approx(66.67, abs=0.05)
    assert finished["weak_topics"] == ["Paging"]

    # Retake creates a new attempt with shuffled order and no answers
    retake_res = await client.post(f"/quizzes/{quiz_id}/attempts")
    assert retake_res.status_code == 200
    retake = retake_res.json()
    assert retake["attempt_id"] != attempt_id
    original_order = [q["id"] for q in body["questions"]]
    assert retake["question_order"] != original_order
    assert set(retake["question_order"]) == set(original_order)
    for q in retake["questions"]:
        assert "answer" not in q


async def test_quiz_fewer_than_five_valid_questions_saves_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id, material_id = await _register_and_seed_indexed_material(
        client, email="quiz.invalid@students.eui.edu.eg"
    )

    too_few = _sample_quiz_json(3)
    fake_model = FakeListChatModel(responses=[too_few, too_few])
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: fake_model)

    res = await client.post(
        "/quizzes/generate",
        json={
            "course_id": course_id,
            "material_ids": [material_id],
            "num_questions": 6,
            "question_type": "mixed",
            "difficulty": "easy",
        },
    )
    assert res.status_code == 502

    quiz_count = await db_session.scalar(select(func.count(Quiz.id)))
    assert quiz_count == 0

    quota_res = await client.get("/chat/quota")
    assert quota_res.json()["used"] == 0


async def test_quiz_ownership_isolation_404(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    course_id, material_id = await _register_and_seed_indexed_material(
        client, email="quiz.owner@students.eui.edu.eg"
    )
    monkeypatch.setattr(
        llm, "get_chat_model", lambda **_: FakeListChatModel(responses=[_sample_quiz_json(5)])
    )
    gen = await client.post(
        "/quizzes/generate",
        json={"course_id": course_id, "material_ids": [material_id], "num_questions": 5},
    )
    quiz_id = gen.json()["quiz_id"]
    attempt_id = gen.json()["attempt_id"]

    await client.post("/auth/logout")
    await client.post(
        "/auth/register",
        json={
            "full_name": "Other User",
            "email": "quiz.other@students.eui.edu.eg",
            "password": "Password123!",
            "password_confirm": "Password123!",
        },
    )
    assert (await client.get(f"/quizzes/{quiz_id}")).status_code == 404
    assert (await client.post(f"/quizzes/{quiz_id}/attempts")).status_code == 404
    assert (await client.post(f"/attempts/{attempt_id}/finish")).status_code == 404
