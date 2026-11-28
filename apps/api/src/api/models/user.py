from datetime import date, datetime
import uuid

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from api.core.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CanvasConnection(Base):
    __tablename__ = "canvas_connections"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    canvas_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    canvas_name: Mapped[str] = mapped_column(String(255), nullable=False)
    token_status: Mapped[str] = mapped_column(String(16), nullable=False, default="valid")
    import_status: Mapped[str] = mapped_column(String(16), nullable=False, default="idle")
    last_import_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIUsage(Base):
    __tablename__ = "ai_usage"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
