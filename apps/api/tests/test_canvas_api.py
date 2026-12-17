from cryptography.fernet import Fernet
import httpx
from httpx import AsyncClient
import pytest
import respx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core import security
from api.core.config import settings
from api.jobs.recovery import recover_unfinished_jobs
from api.models.course import Course, Deadline
from api.models.material import Material
from api.models.user import CanvasConnection
from api.services import canvas_service
from tests.fixtures import make_pdf_bytes

CANVAS_BASE = "https://canvas.eui.test"


async def _register(client: AsyncClient, email: str = "canvas.student@students.eui.edu.eg") -> None:
    res = await client.post(
        "/auth/register",
        json={
            "full_name": "Canvas Student",
            "email": email,
            "password": "Password123!",
            "password_confirm": "Password123!",
        },
    )
    assert res.status_code == 201


@pytest.fixture(autouse=True)
def _canvas_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "canvas_base_url", CANVAS_BASE)
    monkeypatch.setattr(settings, "fernet_key", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setattr(canvas_service, "RATE_LIMIT_MIN_WAIT", 0.0)
    monkeypatch.setattr(canvas_service, "RATE_LIMIT_MAX_WAIT", 0.0)


async def test_canvas_3_page_pagination_encryption_deadlines_and_idempotent_reimport(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await _register(client)
    raw_token = "eui-secret-canvas-token-987654321"
    pdf_data = make_pdf_bytes(["Lecture 1: Canvas imported content on distributed systems."])

    download_calls = 0

    def _download_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal download_calls
        download_calls += 1
        return httpx.Response(200, content=pdf_data)

    with respx.mock(assert_all_called=False) as router:
        router.get(f"{CANVAS_BASE}/api/v1/users/self").mock(
            return_value=httpx.Response(200, json={"id": 42, "name": "Kareem Yasser"})
        )
        # 3-page pagination for active courses
        router.get(f"{CANVAS_BASE}/api/v1/courses", params={"enrollment_state": "active", "per_page": "100"}).mock(
            return_value=httpx.Response(
                200,
                json=[{"id": 101, "name": "Software Engineering", "course_code": "CSE 321"}],
                headers={"Link": f'<{CANVAS_BASE}/api/v1/courses?page=2&per_page=100>; rel="next"'},
            )
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses", params={"page": "2", "per_page": "100"}).mock(
            return_value=httpx.Response(
                200,
                json=[{"id": 102, "name": "Distributed Systems", "course_code": "CSE 410"}],
                headers={"Link": f'<{CANVAS_BASE}/api/v1/courses?page=3&per_page=100>; rel="next"'},
            )
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses", params={"page": "3", "per_page": "100"}).mock(
            return_value=httpx.Response(
                200,
                json=[{"id": 103, "name": "AI Ethics", "course_code": "HUM 201"}],
            )
        )

        # Course 101 has 1 PDF, 1 ignored docx, 1 assignment, 1 quiz
        router.get(f"{CANVAS_BASE}/api/v1/courses/101/assignments").mock(
            return_value=httpx.Response(
                200,
                json=[{"id": 501, "name": "Deliverable 04", "due_at": "2026-12-20T21:00:00Z"}],
            )
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses/101/quizzes").mock(
            return_value=httpx.Response(
                200,
                json=[{"id": 601, "title": "Architecture Quiz", "due_at": "2026-12-22T18:00:00Z"}],
            )
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses/101/files").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": 901,
                        "display_name": "Lecture_01.pdf",
                        "content-type": "application/pdf",
                        "updated_at": "2026-12-10T10:00:00Z",
                        "url": "https://files.canvas.test/901",
                    },
                    {
                        "id": 902,
                        "display_name": "Syllabus.docx",
                        "content-type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "updated_at": "2026-12-10T10:00:00Z",
                        "url": "https://files.canvas.test/902",
                    },
                ],
            )
        )
        router.get("https://files.canvas.test/901").mock(side_effect=_download_handler)

        for cid in ("102", "103"):
            router.get(f"{CANVAS_BASE}/api/v1/courses/{cid}/assignments").mock(
                return_value=httpx.Response(200, json=[])
            )
            router.get(f"{CANVAS_BASE}/api/v1/courses/{cid}/quizzes").mock(
                return_value=httpx.Response(200, json=[])
            )
            router.get(f"{CANVAS_BASE}/api/v1/courses/{cid}/files").mock(
                return_value=httpx.Response(200, json=[])
            )

        # Connect -> runs BackgroundTask import_canvas automatically under ASGITransport
        connect_res = await client.post("/canvas/token", json={"token": raw_token})
        assert connect_res.status_code == 200
        connect_body = connect_res.json()
        assert connect_body["canvas_name"] == "Kareem Yasser"
        assert connect_body["course_count"] == 3
        assert raw_token not in connect_res.text

        # Token is stored encrypted in DB and decrypts cleanly
        conn_row = (await db_session.execute(select(CanvasConnection))).scalar_one()
        assert conn_row.token_encrypted != raw_token
        assert security.decrypt_token(conn_row.token_encrypted) == raw_token

        status_res = await client.get("/canvas/status")
        assert status_res.status_code == 200
        status_body = status_res.json()
        assert status_body["connected"] is True
        assert status_body["import_status"] == "complete"
        assert raw_token not in status_res.text

        # Verify 3 courses, 2 deadlines, 1 indexed material
        courses_res = await client.get("/courses")
        assert len(courses_res.json()) == 3
        se_course = next(c for c in courses_res.json() if c["canvas_id"] == "101")
        detail_res = await client.get(f"/courses/{se_course['id']}")
        detail = detail_res.json()
        assert len(detail["deadlines"]) == 2
        assert {d["kind"] for d in detail["deadlines"]} == {"assignment", "quiz"}
        assert len(detail["materials"]) == 1
        assert detail["materials"][0]["status"] == "indexed"
        assert download_calls == 1

        # Second import: unchanged file is NOT downloaded again and creates zero duplicates
        reimport_res = await client.post("/canvas/import")
        assert reimport_res.status_code == 200
        assert download_calls == 1
        assert await db_session.scalar(select(func.count(Course.id))) == 3
        assert await db_session.scalar(select(func.count(Deadline.id))) == 2
        assert await db_session.scalar(select(func.count(Material.id))) == 1

    # Disconnect removes token row but preserves imported courses
    disc_res = await client.delete("/canvas/token")
    assert disc_res.status_code == 200
    assert (await client.get("/canvas/status")).json()["connected"] is False
    assert len((await client.get("/courses")).json()) == 3


async def test_canvas_401_marks_token_invalid_without_retry(
    client: AsyncClient,
) -> None:
    await _register(client, email="canvas.401@students.eui.edu.eg")

    # First: invalid token on connect returns 400
    with respx.mock:
        respx.get(f"{CANVAS_BASE}/api/v1/users/self").mock(return_value=httpx.Response(401))
        bad_res = await client.post("/canvas/token", json={"token": "revoked-token-12345"})
        assert bad_res.status_code == 400

    # Second: token valid on connect, then revoked (401) during subsequent import
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{CANVAS_BASE}/api/v1/users/self").mock(
            return_value=httpx.Response(200, json={"id": 7, "name": "Fares"})
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses").mock(
            side_effect=[
                httpx.Response(200, json=[]),  # connect: 0 active courses -> no auto-import
                httpx.Response(401),           # manual import -> revoked!
            ]
        )
        ok_res = await client.post("/canvas/token", json={"token": "soon-revoked-token-12345"})
        assert ok_res.status_code == 200

        imp_res = await client.post("/canvas/import")
        assert imp_res.status_code == 200

    status = (await client.get("/canvas/status")).json()
    assert status["connected"] is False
    assert status["token_status"] == "invalid"
    assert status["import_status"] == "failed"


async def test_canvas_rate_limit_retries_then_marks_partial(
    client: AsyncClient,
) -> None:
    await _register(client, email="canvas.429@students.eui.edu.eg")
    attempts = 0

    def _rate_limited(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, text="Rate Limit Exceeded")

    with respx.mock(assert_all_called=False) as router:
        router.get(f"{CANVAS_BASE}/api/v1/users/self").mock(
            return_value=httpx.Response(200, json={"id": 9, "name": "Student"})
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses").mock(
            side_effect=[
                httpx.Response(200, json=[{"id": 201, "name": "Algorithms", "course_code": "CSE 221"}]),
                httpx.Response(200, json=[{"id": 201, "name": "Algorithms", "course_code": "CSE 221"}]),
            ]
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses/201/assignments").mock(
            return_value=httpx.Response(200, json=[])
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses/201/quizzes").mock(
            return_value=httpx.Response(200, json=[])
        )
        router.get(f"{CANVAS_BASE}/api/v1/courses/201/files").mock(side_effect=_rate_limited)

        res = await client.post("/canvas/token", json={"token": "valid-token-rate-limit-123"})
        assert res.status_code == 200

    assert attempts == canvas_service.RATE_LIMIT_MAX_ATTEMPTS
    status = (await client.get("/canvas/status")).json()
    assert status["import_status"] == "partial"


async def test_recovery_marks_running_canvas_import_failed(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await _register(client, email="canvas.recovery@students.eui.edu.eg")
    me = (await client.get("/auth/me")).json()
    import uuid

    db_session.add(
        CanvasConnection(
            user_id=uuid.UUID(me["id"]),
            token_encrypted=security.encrypt_token("valid-token-recovery-123"),
            canvas_user_id="88",
            canvas_name="Recovery Student",
            token_status="valid",
            import_status="running",
        )
    )
    await db_session.commit()

    await recover_unfinished_jobs()

    status = (await client.get("/canvas/status")).json()
    assert status["import_status"] == "failed"
