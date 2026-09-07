"""Moderation result database model.

Stores content-moderation verdicts locally alongside conversation history so an
operator can later see what was flagged and how it was handled. Never stores
credentials, tokens, cookies, passwords or platform account data.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class ModerationRecord(Base):
    __tablename__ = "moderation_records"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    conversation_id: Mapped[int | None] = mapped_column(
        ForeignKey("conversations.id"), nullable=True, index=True
    )
    content_type: Mapped[str] = mapped_column(String(20), default="context")  # "context" | "reply"
    category: Mapped[str] = mapped_column(String(40), default="SAFE")
    severity: Mapped[str] = mapped_column(String(20), default="LOW")
    action: Mapped[str] = mapped_column(String(20), default="ALLOW")
    reason: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self) -> str:
        return f"<ModerationRecord id={self.id} category={self.category!r} action={self.action!r}>"