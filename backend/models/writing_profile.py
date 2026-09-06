"""Writing Profile model - user-defined freelancer writing profiles.

A profile contains all the settings a freelancer needs to customize AI-generated
replies: role, communication style, preferred tone, topics, custom instructions,
example replies, greeting/closing preferences, and preferred reply length.

This replaces the old hardcoded Cloudworker profile with a fully generic,
user-configurable system. Profiles are stored locally and contain no
credentials, tokens, or platform account data.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, Integer, String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class WritingProfile(Base):
    __tablename__ = "writing_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), default="New Profile")
    role: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    communication_style: Mapped[str] = mapped_column(String(100), default="friendly")
    preferred_tone: Mapped[str] = mapped_column(String(50), default="Friendly")
    topics_can_discuss: Mapped[str] = mapped_column(Text, default="")
    topics_to_avoid: Mapped[str] = mapped_column(Text, default="")
    custom_instructions: Mapped[str] = mapped_column(Text, default="")
    example_replies: Mapped[str] = mapped_column(Text, default="")
    greeting_preference: Mapped[str] = mapped_column(Text, default="")
    closing_preference: Mapped[str] = mapped_column(Text, default="")
    min_reply_length: Mapped[int] = mapped_column(Integer, default=10)
    max_reply_length: Mapped[int] = mapped_column(Integer, default=500)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return f"<WritingProfile id={self.id} name={self.name!r} active={self.is_active}>"
