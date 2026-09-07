"""Pydantic schemas for chat operations."""
from typing import Optional, Literal

from pydantic import BaseModel, Field, field_validator

from backend.schemas.moderation import ModerationResult

TONES = [
    "Natural",
    "Friendly",
    "Professional",
    "Casual",
    "Warm",
    "Concise",
    # Backward-compatible aliases for the previous tone names.
    "Conversational",
    "Short",
]

RESPONSE_LENGTHS = ["Short", "Medium", "Long"]

MODIFIERS = [
    "more_engaging",
    "more_direct",
    "more_polite",
    "more_confident",
    "more_empathetic",
    "none",
]

IMPROVEMENT_MODES = [
    "more_natural",
    "shorter",
    "longer",
    "friendlier",
    "more_professional",
    "fix_grammar",
    "improve_clarity",
    "remove_repetition",
    "less_robotic",
]


class ChatContext(BaseModel):
    context: str = Field(
        ...,
        min_length=1,
        max_length=20000,
        description="Recent conversation text the AI should reply to.",
    )
    tone: str = Field(default="Friendly")
    suggestion_count: int = Field(default=3, ge=1, le=5)
    response_length: str = Field(default="Medium")
    modifier: str = Field(default="none")

    @field_validator("tone")
    @classmethod
    def validate_tone(cls, v: str) -> str:
        if v not in TONES:
            raise ValueError(f"tone must be one of {TONES}")
        return v

    @field_validator("response_length")
    @classmethod
    def validate_length(cls, v: str) -> str:
        if v not in RESPONSE_LENGTHS:
            raise ValueError(f"response_length must be one of {RESPONSE_LENGTHS}")
        return v

    @field_validator("modifier")
    @classmethod
    def validate_modifier(cls, v: str) -> str:
        if v not in MODIFIERS:
            raise ValueError(f"modifier must be one of {MODIFIERS}")
        return v

    @field_validator("context")
    @classmethod
    def context_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("context must not be blank")
        return v


class ImproveRequest(BaseModel):
    reply: str = Field(..., min_length=1, max_length=12000)
    instruction: str = Field(default="Make this response clearer and more natural.", max_length=2000)
    tone: str = Field(default="Friendly")
    mode: str = Field(default="")

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v: str) -> str:
        if v and v not in IMPROVEMENT_MODES and v not in MODIFIERS:
            raise ValueError(f"mode must be one of {IMPROVEMENT_MODES}")
        return v


class ReplyCheckRequest(BaseModel):
    reply: str = Field(..., max_length=12000)
    recent_replies: list[str] = Field(default_factory=list)


class ReplyCheckResult(BaseModel):
    flags: list[str]
    warnings: list[str]
    similar: bool
    similarity_score: float
    score: str = "Good"
    passes: bool
    moderation: ModerationResult | None = None


class GenerateResponse(BaseModel):
    suggestions: list[str]
    warnings: list[str]
    char_count: int
    word_count: int
    model: str = "gpt-4o-mini"
    context_moderation: ModerationResult | None = None
    reply_moderations: list[ModerationResult] = Field(default_factory=list)
    blocked: bool = False
    blocked_message: str = ""


class ImproveResponse(BaseModel):
    reply: str
    char_count: int
    word_count: int
    moderation: ModerationResult | None = None


class SuggestionSave(BaseModel):
    """Metadata used when a suggestion is saved to conversation history."""

    conversation_id: Optional[int] = None
    suggestion: str = Field(..., max_length=12000)