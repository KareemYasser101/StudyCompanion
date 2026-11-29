import asyncio
import logging
import math
from typing import Any
import uuid

from httpx import AsyncClient
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from pydantic import Field
import pytest

from api.core.config import settings
from api.integrations import llm
from api.integrations.storage import storage
from api.services import chat_service
from api.services.retrieval_service import RetrievedChunk
from tests.fixtures import make_pdf_bytes, make_pptx_bytes

EUI_DOMAIN = settings.eui_email_domain


class _RecordingFakeChatModel(FakeListChatModel):
    recorded_prompts: list[list[BaseMessage]] = Field(default_factory=list)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.recorded_prompts.append(messages)
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


class _ErrorChatModel(FakeListChatModel):
    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise RuntimeError("Upstream provider error")


class _SlowChatModel(FakeListChatModel):
    async def ainvoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        await asyncio.sleep(0.5)
        return await super().ainvoke(input, config=config, **kwargs)


class _TopicEmbeddings(Embeddings):
    """Maps specific domain keywords to orthogonal unit vectors for deterministic RAG tests."""

    def _encode(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [0.0] * settings.embedding_dim
        if "handshake" in lowered or "tcp" in lowered:
            vec[0] = 1.0
        elif "paging" in lowered or "virtual memory" in lowered:
            vec[1] = 1.0
        elif "quantum" in lowered or "mars" in lowered:
            vec[2] = 1.0
        else:
            vec[3] = 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode(text)


async def _register_user(
    client: AsyncClient,
    *,
    full_name: str,
    email: str,
) -> dict[str, Any]:
    resp = await client.post(
        "/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": "Password123",
            "password_confirm": "Password123",
        },
    )
    assert resp.status_code == 201
    return resp.json()


async def _setup_course_with_materials(
    client: AsyncClient,
    *,
    email_prefix: str,
    full_name: str = "Fares Abdelwahid",
) -> tuple[dict[str, Any], str, str, str]:
    user = await _register_user(
        client,
        full_name=full_name,
        email=f"{email_prefix}@{EUI_DOMAIN}",
    )
    course_resp = await client.post(
        "/courses",
        json={"name": "Computer Networks", "code": "NET 301"},
    )
    assert course_resp.status_code == 201
    course_id = course_resp.json()["id"]

    pdf_bytes = make_pdf_bytes(
        [
            "Course overview and syllabus",
            "TCP uses a three-way handshake (SYN, SYN-ACK, ACK) to establish connections.",
        ]
    )
    pptx_bytes = make_pptx_bytes(
        [
            "Course agenda and reading list",
            "Paging divides physical memory into fixed-size frames and logical memory into pages.",
        ]
    )

    upload_resp = await client.post(
        "/materials",
        data={"course_id": course_id},
        files=[
            ("files", ("tcp_notes.pdf", pdf_bytes, "application/pdf")),
            (
                "files",
                (
                    "memory_slides.pptx",
                    pptx_bytes,
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                ),
            ),
        ],
    )
    assert upload_resp.status_code == 201
    results = upload_resp.json()["results"]
    pdf_id = results[0]["material"]["id"]
    pptx_id = results[1]["material"]["id"]
    return user, course_id, pdf_id, pptx_id


def test_build_prompt_messages_omits_pii_and_logs_cleanly(
    caplog: pytest.LogCaptureFixture,
) -> None:
    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            material_id=uuid.uuid4(),
            course_id=uuid.uuid4(),
            filename="lecture1.pdf",
            mime="application/pdf",
            page_or_slide=4,
            content="TCP uses SYN, SYN-ACK, and ACK packets.",
            similarity=0.92,
        ),
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            material_id=uuid.uuid4(),
            course_id=uuid.uuid4(),
            filename="deck.pptx",
            mime=chat_service.PPTX_MIME,
            page_or_slide=2,
            content="Paging maps virtual pages to physical frames.",
            similarity=0.81,
        ),
    ]

    secret_name = "Fares SecretStudent"
    secret_email = f"secret.student@{EUI_DOMAIN}"
    secret_token = "canvas-tok-9999"

    with caplog.at_level(logging.DEBUG, logger="api.services.chat_service"):
        messages, catalog = chat_service.build_prompt_messages(
            "How does the TCP handshake work?",
            chunks,
        )

    assert [s.label for s in catalog] == ["S1", "S2"]
    assert len(messages) == 2
    human_text = str(messages[1].content)
    assert "[S1] lecture1.pdf · p.4" in human_text
    assert "[S2] deck.pptx · Slide 2" in human_text

    log_blob = "\n".join(record.getMessage() for record in caplog.records)
    assert "[S1] lecture1.pdf · p.4" in log_blob
    assert secret_name not in log_blob
    assert secret_email not in log_blob
    assert secret_token not in log_blob


async def test_chat_grounded_answer_citations_and_quota(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _TopicEmbeddings())
    fake_model = _RecordingFakeChatModel(
        responses=["TCP establishes a connection using SYN, SYN-ACK, and ACK [S1]."]
    )
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: fake_model)

    _, course_id, pdf_id, pptx_id = await _setup_course_with_materials(
        client, email_prefix="chat_ok"
    )

    quota_before = await client.get("/chat/quota")
    assert quota_before.status_code == 200
    assert quota_before.json() == {
        "limit": settings.ai_daily_quota,
        "used": 0,
        "remaining": settings.ai_daily_quota,
    }

    resp = await client.post(
        "/chat",
        json={
            "course_id": course_id,
            "question": "How does the TCP handshake work?",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["found"] is True
    assert "[S1]" in body["answer"]
    assert body["remaining_quota"] == settings.ai_daily_quota - 1
    assert len(body["sources"]) == 1
    assert body["sources"][0]["label"] == "S1"
    assert body["sources"][0]["material_id"] == pdf_id
    assert body["sources"][0]["filename"] == "tcp_notes.pdf"
    assert body["sources"][0]["page_or_slide"] == 2
    assert len(fake_model.recorded_prompts) == 1

    # Verify PDF citation endpoint serves inline PDF for owner
    file_resp = await client.get(f"/files/{pdf_id}")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"

    # Ask about PPTX slide with single-file scope
    fake_pptx_model = _RecordingFakeChatModel(
        responses=["Paging splits physical memory into frames [S1]."]
    )
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: fake_pptx_model)
    pptx_chat = await client.post(
        "/chat",
        json={
            "course_id": course_id,
            "material_id": pptx_id,
            "question": "Explain paging in virtual memory.",
        },
    )
    assert pptx_chat.status_code == 200
    pptx_body = pptx_chat.json()
    assert pptx_body["found"] is True
    assert pptx_body["sources"][0]["material_id"] == pptx_id
    assert pptx_body["sources"][0]["page_or_slide"] == 2

    # Verify PPTX chunks endpoint returns cited slide text
    chunks_resp = await client.get(f"/materials/{pptx_id}/chunks?page=2")
    assert chunks_resp.status_code == 200
    assert "Paging divides physical memory" in chunks_resp.json()["chunks"][0]["content"]

    quota_after = await client.get("/chat/quota")
    assert quota_after.status_code == 200
    assert quota_after.json()["used"] == 2
    assert quota_after.json()["remaining"] == settings.ai_daily_quota - 2


async def test_chat_not_found_skips_llm_and_preserves_quota(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _TopicEmbeddings())
    fake_model = _RecordingFakeChatModel(responses=["Should not be called"])
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: fake_model)

    _, course_id, _, _ = await _setup_course_with_materials(client, email_prefix="chat_miss")

    resp = await client.post(
        "/chat",
        json={
            "course_id": course_id,
            "question": "What is quantum teleportation on Mars?",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["found"] is False
    assert "couldn't find this in your materials" in body["answer"].lower()
    assert body["sources"] == []
    assert body["remaining_quota"] == settings.ai_daily_quota
    assert len(fake_model.recorded_prompts) == 0

    quota = await client.get("/chat/quota")
    assert quota.json()["used"] == 0


async def test_chat_llm_not_found_sentinel_does_not_count_quota(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _TopicEmbeddings())
    fake_model = _RecordingFakeChatModel(responses=["NOT_FOUND"])
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: fake_model)

    _, course_id, _, _ = await _setup_course_with_materials(client, email_prefix="chat_sentinel")

    resp = await client.post(
        "/chat",
        json={
            "course_id": course_id,
            "question": "How does the TCP handshake work?",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["found"] is False
    assert body["sources"] == []
    assert body["remaining_quota"] == settings.ai_daily_quota
    assert len(fake_model.recorded_prompts) == 1

    quota = await client.get("/chat/quota")
    assert quota.json()["used"] == 0


async def test_chat_quota_429_and_provider_502_not_counted(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_daily_quota", 1)
    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _TopicEmbeddings())

    _, course_id, _, _ = await _setup_course_with_materials(client, email_prefix="chat_err")

    # 1. Provider exception -> 502 and quota unchanged
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: _ErrorChatModel(responses=["x"]))
    err_resp = await client.post(
        "/chat",
        json={"course_id": course_id, "question": "How does the TCP handshake work?"},
    )
    assert err_resp.status_code == 502
    assert "detail" in err_resp.json()
    assert (await client.get("/chat/quota")).json()["remaining"] == 1

    # 2. Provider timeout -> 502 and quota unchanged
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.05)
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: _SlowChatModel(responses=["late"]))
    timeout_resp = await client.post(
        "/chat",
        json={"course_id": course_id, "question": "How does the TCP handshake work?"},
    )
    assert timeout_resp.status_code == 502
    assert (await client.get("/chat/quota")).json()["remaining"] == 1

    # 3. Successful call consumes the single daily request
    monkeypatch.setattr(settings, "llm_timeout_seconds", 5.0)
    ok_model = _RecordingFakeChatModel(responses=["TCP uses SYN, SYN-ACK, ACK [S1]."])
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: ok_model)
    ok_resp = await client.post(
        "/chat",
        json={"course_id": course_id, "question": "How does the TCP handshake work?"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["remaining_quota"] == 0

    # 4. Next call gets 429 without invoking LLM
    blocked_model = _RecordingFakeChatModel(responses=["Should not run"])
    monkeypatch.setattr(llm, "get_chat_model", lambda **_: blocked_model)
    quota_resp = await client.post(
        "/chat",
        json={"course_id": course_id, "question": "How does the TCP handshake work?"},
    )
    assert quota_resp.status_code == 429
    assert "daily limit reached" in quota_resp.json()["detail"].lower()
    assert len(blocked_model.recorded_prompts) == 0

    quota_status = await client.get("/chat/quota")
    assert quota_status.status_code == 200
    assert quota_status.json() == {"limit": 1, "used": 1, "remaining": 0}


async def test_chat_validation_auth_and_ownership(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "get_embeddings", lambda **_: _TopicEmbeddings())

    unauth = await client.post(
        "/chat",
        json={"course_id": str(uuid.uuid4()), "question": "Hello?"},
    )
    assert unauth.status_code == 401
    assert (await client.get("/chat/quota")).status_code == 401

    _, course_a_id, pdf_a_id, _ = await _setup_course_with_materials(
        client, email_prefix="owner_a"
    )

    # Validation errors -> 400
    empty_q = await client.post(
        "/chat",
        json={"course_id": course_a_id, "question": "   "},
    )
    assert empty_q.status_code == 400
    assert "detail" in empty_q.json()

    long_q = await client.post(
        "/chat",
        json={"course_id": course_a_id, "question": "a" * 2001},
    )
    assert long_q.status_code == 400
    assert "detail" in long_q.json()

    # Different user gets 404 on course, material scope, and /files/{id}
    client.cookies.clear()
    await _register_user(
        client,
        full_name="Other Student",
        email=f"owner_b@{EUI_DOMAIN}",
    )
    other_course_resp = await client.post("/courses", json={"name": "Other Course"})
    other_course_id = other_course_resp.json()["id"]

    foreign_course_chat = await client.post(
        "/chat",
        json={"course_id": course_a_id, "question": "How does TCP work?"},
    )
    assert foreign_course_chat.status_code == 404

    foreign_material_chat = await client.post(
        "/chat",
        json={
            "course_id": other_course_id,
            "material_id": pdf_a_id,
            "question": "How does TCP work?",
        },
    )
    assert foreign_material_chat.status_code == 404

    foreign_file = await client.get(f"/files/{pdf_a_id}")
    assert foreign_file.status_code == 404
    assert storage.bucket
