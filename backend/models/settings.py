"""User application settings stored locally.

Only UI/behavior preferences and AI config are stored. Never credentials,
tokens, cookies or account passwords.
"""
from __future__ import annotations

from sqlalchemy import Integer, String, Float, Boolean

from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class Settings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    default_tone: Mapped[str] = mapped_column(String(50), default="Friendly")
    typing_interval: Mapped[float] = mapped_column(Float, default=0.01)
    countdown_seconds: Mapped[int] = mapped_column(Integer, default=5)
    autotype_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    theme: Mapped[str] = mapped_column(String(20), default="dark")
    ai_model: Mapped[str] = mapped_column(String(100), default="gpt-4o-mini")