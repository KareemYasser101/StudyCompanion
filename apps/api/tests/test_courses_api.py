import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.integrations.storage import storage
from api.models.course import Course
from tests.fixtures import make_pdf_bytes

EUI_DOMAIN = settings.eui_email_domain


async def _register_and_get_user_id(client: AsyncClient, email_prefix: str) -> uuid.UUID:
    resp = await client.post(
        "/auth/register",
        json={
            "full_name": "Student User",
            "email": f"{email_prefix}@{EUI_DOMAIN}",
            "password": "Password123",
            "password_confirm": "Password123",
        },
    )
    assert resp.status_code == 201
    return uuid.UUID(resp.json()["id"])


async def test_course_crud_and_file_counts(client: AsyncClient) -> None:
    await _register_and_get_user_id(client, "courses1")

    empty_resp = await client.get("/courses")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []

    create_resp = await client.post(
        "/courses",
        json={"name": "Operating Systems", "code": "CSE 321"},
    )
    assert create_resp.status_code == 201
    course = create_resp.json()
    assert course["name"] == "Operating Systems"
    assert course["code"] == "CSE 321"
    assert course["source"] == "manual"
    assert course["file_count"] == 0

    pdf = make_pdf_bytes(["OS Lecture 1", "Processes and threads"])
    upload_resp = await client.post(
        "/materials",
        data={"course_id": course["id"]},
        files=[("files", ("os1.pdf", pdf, "application/pdf"))],
    )
    assert upload_resp.status_code == 201

    list_resp = await client.get("/courses")
    assert list_resp.status_code == 200
    assert list_resp.json()[0]["file_count"] == 1

    detail_resp = await client.get(f"/courses/{course['id']}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["deadlines"] == []
    assert len(detail["materials"]) == 1
    assert detail["materials"][0]["filename"] == "os1.pdf"

    material_id = detail["materials"][0]["id"]
    user_id = detail["materials"][0]["course_id"]
    assert user_id == course["id"]

    # Delete manual course and verify RustFS object is removed
    del_resp = await client.delete(f"/courses/{course['id']}")
    assert del_resp.status_code == 200

    after_list = await client.get("/courses")
    assert after_list.status_code == 200
    assert after_list.json() == []

    objects = storage._get_client().list_objects_v2(Bucket=storage.bucket).get("Contents", [])
    assert not any(material_id in obj["Key"] for obj in objects)


async def test_course_validation_and_ownership(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_a = await _register_and_get_user_id(client, "ownera")

    bad_empty = await client.post("/courses", json={"name": "   "})
    assert bad_empty.status_code == 400

    bad_long = await client.post("/courses", json={"name": "x" * 101})
    assert bad_long.status_code == 400

    created = await client.post("/courses", json={"name": "Algorithms"})
    assert created.status_code == 201
    course_a_id = created.json()["id"]

    # Insert a Canvas-sourced course directly to verify delete protection
    canvas_course = Course(
        user_id=user_a,
        source="canvas",
        canvas_id="canvas-99",
        name="Canvas Course",
        code="CNV 100",
    )
    db_session.add(canvas_course)
    await db_session.commit()
    await db_session.refresh(canvas_course)

    del_canvas = await client.delete(f"/courses/{canvas_course.id}")
    assert del_canvas.status_code == 400

    # Switch to user B
    await client.post("/auth/logout")
    await _register_and_get_user_id(client, "ownerb")

    assert (await client.get(f"/courses/{course_a_id}")).status_code == 404
    assert (await client.delete(f"/courses/{course_a_id}")).status_code == 404
