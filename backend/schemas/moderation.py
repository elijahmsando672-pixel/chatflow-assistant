"""Pydantic schemas for content moderation."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ModerationResult(BaseModel):
    """A single moderation classification.

    Shared by every pipeline step (context, suggested reply, autotype gate).
    """

    category: str = "SAFE"
    severity: str = "LOW"
    action: str = "ALLOW"
    reason: str = "No unsafe content detected."


class ModerationRecordOut(ModerationResult):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content_type: str = Field(default="context")
    created_at: datetime


class ModerationCheckRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)