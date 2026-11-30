from datetime import UTC, datetime, date
import uuid

from cryptography.fernet import Fernet
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from api.core import config, security
from api.core.errors import BadRequestError, QuotaExceededError
from api.integrations import llm
from api.schemas.auth import RegisterRequest
from api.services import ai_usage_service, auth_service


def test_validate_eui_email_accepts_configured_domain() -> None:
    expected_domain = config.settings.eui_email_domain
    assert (
        auth_service.validate_eui_email(f"  Student.One@{expected_domain.upper()} ")
        == f"student.one@{expected_domain.lower()}"
    )
    assert (
        auth_service.validate_eui_email(f"22-101100@students.{expected_domain}")
        == f"22-101100@students.{expected_domain.lower()}"
    )


@pytest.mark.parametrize(
    "invalid_email",
    [
        "student@gmail.com",
        f"student@fake{config.settings.eui_email_domain}",
        f"student@.{config.settings.eui_email_domain}",
    ],
)
def test_validate_eui_email_rejects_external_domain(invalid_email: str) -> None:
    with pytest.raises(BadRequestError):
        auth_service.validate_eui_email(invalid_email)


@pytest.mark.parametrize(
    ("password", "confirm"),
    [
        ("Short1A", "Short1A"),
        ("lowercase1", "lowercase1"),
        ("UPPERCASE1", "UPPERCASE1"),
        ("NoDigitsHere", "NoDigitsHere"),
        ("ValidPass1", "Different1"),
    ],
)
def test_validate_password_strength_rejects_invalid(password: str, confirm: str) -> None:
    with pytest.raises(BadRequestError):
        auth_service.validate_password_strength(password, confirm)


def test_password_hash_and_jwt_and_fernet(monkeypatch: pytest.MonkeyPatch) -> None:
    hashed = security.hash_password("StudyPass123")
    assert hashed != "StudyPass123"
    assert hashed.startswith("$2")
    assert security.verify_password("StudyPass123", hashed)
    assert not security.verify_password("WrongPass123", hashed)

    uid = uuid.uuid4()
    token = security.create_access_token(uid)
    assert security.decode_access_token(token) == uid
    assert security.decode_access_token("not-a-jwt") is None

    test_key = Fernet.generate_key().decode()
    monkeypatch.setattr(config.settings, "fernet_key", test_key)
    encrypted = security.encrypt_token("canvas-secret-token")
    assert encrypted != "canvas-secret-token"
    assert security.decrypt_token(encrypted) == "canvas-secret-token"


def test_ai_quota_day_uses_cairo_timezone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config.settings, "ai_quota_timezone", "Africa/Cairo")
    assert ai_usage_service._current_quota_day(datetime(2026, 11, 29, 21, 30, tzinfo=UTC)) == date(
        2026, 11, 29
    )
    assert ai_usage_service._current_quota_day(datetime(2026, 11, 29, 22, 30, tzinfo=UTC)) == date(
        2026, 11, 30
    )


def test_llm_factories_are_lazy_and_require_env_only_when_called(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.settings, "llm_provider", "")
    monkeypatch.setattr(config.settings, "llm_model", "")
    monkeypatch.setattr(config.settings, "embedding_provider", "")
    monkeypatch.setattr(config.settings, "embedding_model", "")
    monkeypatch.setattr(config.settings, "llm_api_key", "")
    monkeypatch.setattr(config.settings, "embedding_api_key", "")
    with pytest.raises(RuntimeError):
        llm.get_chat_model()
    with pytest.raises(RuntimeError):
        llm.get_embeddings()


def test_groq_chat_uses_openai_compatible_base_url_and_separate_embedding_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.settings, "llm_provider", "groq")
    monkeypatch.setattr(config.settings, "llm_model", "llama-3.3-70b-versatile")
    monkeypatch.setattr(config.settings, "llm_api_key", "gsk_test_key")
    monkeypatch.setattr(config.settings, "embedding_provider", "google_genai")
    monkeypatch.setattr(config.settings, "embedding_model", "gemini-embedding-001")
    monkeypatch.setattr(config.settings, "embedding_api_key", "google_test_key")

    chat_model = llm.get_chat_model()
    assert getattr(chat_model, "model_name", None) == "llama-3.3-70b-versatile"
    assert getattr(chat_model, "openai_api_base", None) == "https://api.groq.com/openai/v1"

    embeddings = llm.get_embeddings()
    assert isinstance(embeddings, llm._GoogleEmbeddingsAdapter)


async def test_ai_quota_enforcement(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config.settings, "ai_daily_quota", 2)
    user, _ = await auth_service.register(
        db_session,
        RegisterRequest(
            full_name="Quota Student",
            email=f"quota@{config.settings.eui_email_domain}",
            password="Password1",
            password_confirm="Password1",
        ),
    )

    assert await ai_usage_service.check_quota(db_session, user.id) == 2
    assert await ai_usage_service.record_usage(db_session, user.id) == 1
    assert await ai_usage_service.check_quota(db_session, user.id) == 1
    assert await ai_usage_service.record_usage(db_session, user.id) == 2
    with pytest.raises(QuotaExceededError):
        await ai_usage_service.check_quota(db_session, user.id)
