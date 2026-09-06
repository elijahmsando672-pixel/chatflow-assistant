"""Pydantic schemas for chat operations."""
from typing import Optional

from pydantic import BaseModel, Field, field_validator

TONES = ["Friendly", "Casual", "Professional", "Warm", "Short", "Conversational"]


class ChatContext(BaseModel):
    context: str = Field(
        ...,
        min_length=1,
        max_length=20000,
        description="Recent conversation text the AI should reply to.",
    )
    tone: str = Field(default="Friendly")
    suggestion_count: int = Field(default=3, ge=1, le=5)

    # Human review gate: generation is read-only output, never sent.
    @field_validator("tone")
    @classmethod
    def validate_tone(cls, v: str) -> str:
        if v not in TONES:
            raise ValueError(f"tone must be one of {TONES}")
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


class ReplyCheckRequest(BaseModel):
    reply: str = Field(..., max_length=12000)
    recent_replies: list[str] = Field(default_factory=list)


class ReplyCheckResult(BaseModel):
    flags: list[str]
    warnings: list[str]
    similar: bool
    similarity_score: float
    passes: bool


class GenerateResponse(BaseModel):
    suggestions: list[str]
    warnings: list[str]
    char_count: int
    word_count: int
    model: str = "gpt-4o-mini"


class ImproveResponse(BaseModel):
    reply: str
    char_count: int
    word_count: int


class SuggestionSave(BaseModel):
    """Metadata used when a suggestion is saved to conversation history."""

    conversation_id: Optional[int] = None
    suggestion: str = Field(..., max_length=12000)