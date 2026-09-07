"""Pydantic schemas for settings and conversations."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.chat import TONES
from backend.schemas.moderation import ModerationRecordOut

THEME_MODES = ["dark", "light", "system"]
RESPONSE_LENGTHS = ["Short", "Medium", "Long"]
EMOJI_PREFERENCES = ["None", "Use sparingly", "Moderate", "Frequent"]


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
    moderation_results: list[ModerationRecordOut] = Field(default_factory=list)


class ConversationListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    customer_label: str
    created_at: datetime
    suggestions_count: int = 0


class SettingsUpdate(BaseModel):
    # AI settings
    default_tone: str = Field(default="Friendly")
    ai_model: str = Field(default="gpt-4o-mini", max_length=100)
    temperature: float = Field(default=0.8, ge=0.0, le=2.0)
    default_response_length: str = Field(default="Medium")
    # Writing settings
    preferred_style: str = Field(default="", max_length=100)
    emoji_preference: str = Field(default="Use sparingly", max_length=20)
    active_profile_id: Optional[int] = Field(default=None)
    # Autotype settings
    typing_interval: float = Field(default=0.01, ge=0.0, le=5.0)
    countdown_seconds: int = Field(default=5, ge=1, le=30)
    autotype_enabled: bool = Field(default=False)
    # UI
    theme: str = Field(default="dark", pattern="^(dark|light|system)$")


class SettingsOut(BaseModel):
    # AI settings
    default_tone: str
    ai_model: str
    temperature: float
    default_response_length: str
    # Writing settings
    preferred_style: str
    emoji_preference: str
    active_profile_id: Optional[int]
    # Autotype settings
    typing_interval: float
    countdown_seconds: int
    autotype_enabled: bool
    # UI
    theme: str


class AutotypeStart(BaseModel):
    text: str = Field(..., max_length=12000)
    interval: float = Field(default=0.01, ge=0.0, le=5.0)
    countdown_seconds: int = Field(default=5, ge=0, le=30)
    approved: bool = Field(default=False, description="Explicit human approval for flagged content.")