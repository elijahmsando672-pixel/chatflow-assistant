"""Pydantic schemas for settings and conversations."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.chat import TONES


class ConversationCreate(BaseModel):
    title: str = Field(default="Untitled conversation", max_length=255)
    customer_label: str = Field(default="Customer", max_length=255)
    tone: str = Field(default="Friendly")
    messages: str = Field(default="", max_length=50000)
    suggestions: list[str] = Field(default_factory=list)


class ConversationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    customer_label: Optional[str] = Field(default=None, max_length=255)
    suggestions: Optional[list[str]] = None


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    customer_label: str
    tone: str
    messages: str
    suggestions: list[str]
    created_at: datetime


class ConversationListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    customer_label: str
    created_at: datetime
    suggestions_count: int = 0


class SettingsUpdate(BaseModel):
    default_tone: str = Field(default="Friendly")
    typing_interval: float = Field(default=0.01, ge=0.0, le=5.0)
    countdown_seconds: int = Field(default=5, ge=1, le=30)
    autotype_enabled: bool = Field(default=False)
    theme: str = Field(default="dark", pattern="^(dark|light)$")
    ai_model: str = Field(default="gpt-4o-mini", max_length=100)


class SettingsOut(BaseModel):
    default_tone: str
    typing_interval: float
    countdown_seconds: int
    autotype_enabled: bool
    theme: str
    ai_model: str


class AutotypeStart(BaseModel):
    text: str = Field(..., max_length=12000)
    interval: float = Field(default=0.01, ge=0.0, le=5.0)
    countdown_seconds: int = Field(default=5, ge=0, le=30)