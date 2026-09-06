"""Knowledge Base model - user-defined instructions and examples that guide
the AI's reply generation.

This stores free-form guidelines / style rules / example replies the operator
wants the AI to follow. It is local-only and holds no credentials, tokens or
account data. It is used to tailor suggestions to what the freelancer does.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Integer, Text, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class KnowledgeBase(Base):
    __tablename__ = "knowledge_base"

    id: Mapped[int] = mapped_column(primary_key=True)
    # A name for this knowledge base, e.g. "Cloudworker Freelancer".
    name: Mapped[str] = mapped_column(String(255), default="My Knowledge Base")
    # Free-form custom instructions / guidelines the AI should follow.
    instructions: Mapped[str] = mapped_column(Text, default="")
    # Examples as extra context the AI can mimic (e.g. ideal customer replies).
    examples: Mapped[str] = mapped_column(Text, default="")
    # Whether this knowledge base is active and should be injected into prompts.
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self) -> str:
        return f"<KnowledgeBase id={self.id} name={self.name!r} enabled={self.enabled}>"
