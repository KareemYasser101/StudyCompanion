from datetime import UTC, datetime, timedelta
import uuid

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.integrations.storage import storage
from api.models import Course, Deadline, Flashcard, Material, Quiz, QuizAttempt, User
from tests.fixtures import make_pdf_bytes

PASSWORD = "Password123!"


async def _register(client: AsyncClient, email: str, name: str = "Dash Student") -> str:
    res = await client.post(
        "/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": PASSWORD,
            "password_confirm": PASSWORD,
        },
    )
    assert res.status_code == 201
    return res.json()["id"]


async def _seed_study_data(db: AsyncSession, user_id: uuid.UUID) -> Course:
    now = datetime.now(UTC)
    course = Course(user_id=user_id, source="manual", name="Operating Systems", code="CSE 312")
    db.add(course)
    await db.flush()

    for idx, status in enumerate(["indexed", "indexed", "failed"]):
        db.add(
            Material(
                user_id=user_id,
                course_id=course.id,
                source="manual",
                filename=f"lecture{idx}.pdf",
                mime="application/pdf",
                object_key=f"{user_id}/{uuid.uuid4()}/lecture{idx}.pdf",
                size_bytes=100,
                sha256=f"{idx}" * 64,
                status=status,
            )
        )

    db.add_all(
        [
            Deadline(course_id=course.id, canvas_id="a1", kind="assignment", title="Lab 3",
                     due_at=now + timedelta(days=1)),
            Deadline(course_id=course.id, canvas_id="a2", kind="assignment", title="Project",
                     due_at=now + timedelta(days=10)),
            Deadline(course_id=course.id, canvas_id="a3", kind="quiz", title="Final",
                     due_at=now + timedelta(days=30)),
            Deadline(course_id=course.id, canvas_id="a4", kind="assignment", title="Old",
                     due_at=now - timedelta(days=2)),
        ]
    )

    source = {"label": "S1", "filename": "lecture0.pdf", "page_or_slide": 1}
    db.add_all(
        [
            Flashcard(user_id=user_id, course_id=course.id, front="Q1", back="A1", topic="Paging",
                      source=source, due_at=now - timedelta(days=1)),
            Flashcard(user_id=user_id, course_id=course.id, front="Q2", back="A2", topic="Paging",
                      source=source, due_at=now - timedelta(minutes=5)),
            Flashcard(user_id=user_id, course_id=course.id, front="Q3", back="A3", topic="TLB",
                      source=source, due_at=now + timedelta(days=5)),
        ]
    )

    quiz = Quiz(user_id=user_id, course_id=course.id, title="VM Quiz", difficulty="medium",
                material_ids=["m-1"])
    db.add(quiz)
    await db.flush()
    db.add_all(
        [
            QuizAttempt(quiz_id=quiz.id, user_id=user_id, question_order=[], score=40.0,
                        weak_topics=["Paging", "TLB"], finished_at=now - timedelta(hours=2)),
            QuizAttempt(quiz_id=quiz.id, user_id=user_id, question_order=[], score=80.0,
                        weak_topics=["Paging"], finished_at=now - timedelta(hours=1)),
            # unfinished attempts never count
            QuizAttempt(quiz_id=quiz.id, user_id=user_id, question_order=[], score=None,
                        weak_topics=None, finished_at=None),
        ]
    )
    await db.commit()
    return course


async def test_dashboard_requires_login(client: AsyncClient) -> None:
    res = await client.get("/dashboard")
    assert res.status_code == 401


async def test_dashboard_empty_for_new_user(client: AsyncClient) -> None:
    await _register(client, "empty.dash@students.eui.edu.eg")
    res = await client.get("/dashboard")
    assert res.status_code == 200
    body = res.json()
    assert body["cards"] == {
        "flashcards_due_today": 0,
        "average_quiz_score": None,
        "next_deadline": None,
        "indexed_materials": 0,
    }
    assert body["upcoming_deadlines"] == []
    assert body["weak_topics"] == []
    assert body["recent_quizzes"] == []


async def test_dashboard_aggregates_and_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # Another user's data must never leak into this dashboard.
    other_id = await _register(client, "other.dash@students.eui.edu.eg")
    await _seed_study_data(db_session, uuid.UUID(other_id))
    await client.post("/auth/logout")

    user_id = await _register(client, "main.dash@students.eui.edu.eg")
    course = await _seed_study_data(db_session, uuid.UUID(user_id))

    res = await client.get("/dashboard")
    assert res.status_code == 200
    body = res.json()

    cards = body["cards"]
    assert cards["flashcards_due_today"] == 2
    assert cards["average_quiz_score"] == 60.0
    assert cards["indexed_materials"] == 2
    assert cards["next_deadline"]["title"] == "Lab 3"

    assert [d["title"] for d in body["upcoming_deadlines"]] == ["Lab 3", "Project"]
    assert [d["title"] for d in body["due_today"]["deadlines"]] == ["Lab 3"]
    assert body["due_today"]["flashcards"] == [
        {"course_id": str(course.id), "course_name": "Operating Systems", "due_count": 2}
    ]

    assert [q["score"] for q in body["recent_quizzes"]] == [80.0, 40.0]
    assert [w["topic"] for w in body["weak_topics"]] == ["Paging", "TLB"]
    assert body["weak_topics"][0]["course_id"] == str(course.id)
    assert body["weak_topics"][0]["material_ids"] == ["m-1"]


async def test_settings_get_and_update_name(client: AsyncClient) -> None:
    await _register(client, "settings.student@students.eui.edu.eg")
    res = await client.get("/settings")
    assert res.status_code == 200
    assert res.json()["user"]["full_name"] == "Dash Student"
    assert res.json()["canvas"]["connected"] is False

    res = await client.put("/settings", json={"full_name": "  Renamed Student  "})
    assert res.status_code == 200
    assert res.json()["full_name"] == "Renamed Student"
    assert (await client.get("/auth/me")).json()["full_name"] == "Renamed Student"

    res = await client.put("/settings", json={"full_name": "   "})
    assert res.status_code == 400


async def test_change_password_flow(client: AsyncClient) -> None:
    email = "pw.student@students.eui.edu.eg"
    await _register(client, email)
    new_pw = "NewPassword456"

    wrong = await client.put(
        "/settings/password",
        json={"current_password": "WrongPass1", "new_password": new_pw,
              "new_password_confirm": new_pw},
    )
    assert wrong.status_code == 400
    assert "incorrect" in wrong.json()["detail"].lower()

    weak = await client.put(
        "/settings/password",
        json={"current_password": PASSWORD, "new_password": "short",
              "new_password_confirm": "short"},
    )
    assert weak.status_code == 400

    ok = await client.put(
        "/settings/password",
        json={"current_password": PASSWORD, "new_password": new_pw,
              "new_password_confirm": new_pw},
    )
    assert ok.status_code == 200

    await client.post("/auth/logout")
    old_login = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert old_login.status_code == 401
    new_login = await client.post("/auth/login", json={"email": email, "password": new_pw})
    assert new_login.status_code == 200


async def test_delete_account_wrong_password_keeps_everything(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user_id = await _register(client, "keep.student@students.eui.edu.eg")
    res = await client.request("DELETE", "/account", json={"password": "WrongPass1"})
    assert res.status_code == 400
    assert await db_session.get(User, uuid.UUID(user_id)) is not None
    assert (await client.get("/auth/me")).status_code == 200


async def test_delete_account_removes_rows_files_and_login(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    email = "delete.student@students.eui.edu.eg"
    user_id = await _register(client, email)
    uid = uuid.UUID(user_id)

    course_res = await client.post("/courses", json={"name": "Networks", "code": "CSE 351"})
    course_id = course_res.json()["id"]
    upload = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[("files", ("net.pdf", make_pdf_bytes(["TCP uses a three-way handshake."]),
                          "application/pdf"))],
    )
    assert upload.status_code == 201
    await _seed_study_data(db_session, uid)

    listed = storage._get_client().list_objects_v2(Bucket=storage.bucket, Prefix=f"{user_id}/")
    assert listed.get("KeyCount", 0) >= 1

    res = await client.request("DELETE", "/account", json={"password": PASSWORD})
    assert res.status_code == 200

    db_session.expire_all()
    assert await db_session.get(User, uid) is None
    for model in (Course, Material, Flashcard, Quiz, QuizAttempt):
        count = await db_session.scalar(
            select(func.count()).select_from(model).where(model.user_id == uid)
        )
        assert count == 0, model.__name__

    listed = storage._get_client().list_objects_v2(Bucket=storage.bucket, Prefix=f"{user_id}/")
    assert listed.get("KeyCount", 0) == 0

    assert (await client.get("/auth/me")).status_code == 401
    login = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 401
