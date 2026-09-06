"""Pydantic schemas for writing profiles."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class WritingProfileCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    role: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=10000)
    communication_style: str = Field(default="friendly", max_length=100)
    preferred_tone: str = Field(default="Friendly", max_length=50)
    topics_can_discuss: str = Field(default="", max_length=10000)
    topics_to_avoid: str = Field(default="", max_length=10000)
    custom_instructions: str = Field(default="", max_length=50000)
    example_replies: str = Field(default="", max_length=50000)
    greeting_preference: str = Field(default="", max_length=5000)
    closing_preference: str = Field(default="", max_length=5000)
    min_reply_length: int = Field(default=10, ge=0, le=5000)
    max_reply_length: int = Field(default=500, ge=0, le=50000)


class WritingProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    role: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = Field(default=None, max_length=10000)
    communication_style: Optional[str] = Field(default=None, max_length=100)
    preferred_tone: Optional[str] = Field(default=None, max_length=50)
    topics_can_discuss: Optional[str] = Field(default=None, max_length=10000)
    topics_to_avoid: Optional[str] = Field(default=None, max_length=10000)
    custom_instructions: Optional[str] = Field(default=None, max_length=50000)
    example_replies: Optional[str] = Field(default=None, max_length=50000)
    greeting_preference: Optional[str] = Field(default=None, max_length=5000)
    closing_preference: Optional[str] = Field(default=None, max_length=5000)
    min_reply_length: Optional[int] = Field(default=None, ge=0, le=5000)
    max_reply_length: Optional[int] = Field(default=None, ge=0, le=50000)


class WritingProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str
    description: str
    communication_style: str
    preferred_tone: str
    topics_can_discuss: str
    topics_to_avoid: str
    custom_instructions: str
    example_replies: str
    greeting_preference: str
    closing_preference: str
    min_reply_length: int
    max_reply_length: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WritingProfileListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime