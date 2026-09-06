"""Knowledge Base model - user-defined instructions and examples that guide
the AI's reply generation.

Stores free-form guidelines, frequently used phrases, custom instructions and
example replies that the operator wants the AI to follow. It is local-only and
holds no credentials, tokens or account data. It is used to tailor suggestions
to what the operator does.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, Integer, Text, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class KnowledgeBase(Base):
    __tablename__ = "knowledge_base"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), default="My Knowledge Base")
    guidelines: Mapped[str] = mapped_column(Text, default="")
    frequently_used_phrases: Mapped[str] = mapped_column(Text, default="")
    custom_instructions: Mapped[str] = mapped_column(Text, default="")
    examples: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self) -> str:
        return f"<KnowledgeBase id={self.id} name={self.name!r} enabled={self.enabled}>"