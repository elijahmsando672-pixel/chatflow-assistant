"""User application settings stored locally.

Stores UI/behavior preferences, AI config, writing preferences and privacy
settings. Never credentials, tokens, cookies or account passwords.
"""
from __future__ import annotations

from sqlalchemy import Float, Integer, String, Boolean

from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class Settings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    # AI settings
    default_tone: Mapped[str] = mapped_column(String(50), default="Friendly")
    ai_model: Mapped[str] = mapped_column(String(100), default="gpt-4o-mini")
    temperature: Mapped[float] = mapped_column(Float, default=0.8)
    default_response_length: Mapped[str] = mapped_column(String(20), default="Medium")
    # Writing settings
    preferred_style: Mapped[str] = mapped_column(String(100), default="")
    emoji_preference: Mapped[str] = mapped_column(String(20), default="Use sparingly")
    active_profile_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Autotype settings
    typing_interval: Mapped[float] = mapped_column(Float, default=0.01)
    countdown_seconds: Mapped[int] = mapped_column(Integer, default=5)
    autotype_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # UI
    theme: Mapped[str] = mapped_column(String(20), default="dark")