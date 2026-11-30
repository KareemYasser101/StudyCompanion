from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[5]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://study:study@localhost:5442/study"

    s3_endpoint: str = "http://localhost:9010"
    s3_access_key: str = "change-me"
    s3_secret_key: str = "change-me"
    s3_bucket: str = "materials"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24
    cookie_name: str = "access_token"
    cookie_secure: bool = False

    fernet_key: str = ""
    eui_email_domain: str = "eui.edu.eg"
    canvas_base_url: str = ""

    llm_provider: str = ""
    llm_model: str = ""
    embedding_provider: str = ""
    embedding_model: str = ""
    embedding_dim: int = 1536
    llm_api_key: str = ""
    embedding_api_key: str = ""
    ai_daily_quota: int = 50
    ai_quota_timezone: str = "Africa/Cairo"
    retrieval_similarity_threshold: float = 0.30
    llm_timeout_seconds: float = 30.0


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
