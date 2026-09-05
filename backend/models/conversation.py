"""Conversation database model.

Conversations store locally saved chat context. Password, cookie, token and
credential data are explicitly never stored here.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), default="Untitled conversation")
    customer_label: Mapped[str] = mapped_column(String(255), default="Customer")
    tone: Mapped[str] = mapped_column(String(50), default="Friendly")
    messages: Mapped[str] = mapped_column(Text, default="")  # raw context text
    suggestions_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # relationship not used for now; messages stored as text blob for simplicity
    def __repr__(self) -> str:
        return f"<Conversation id={self.id} title={self.title!r}>"
