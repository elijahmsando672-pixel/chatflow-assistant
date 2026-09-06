"""Pydantic schemas for the knowledge base."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeBaseUpdate(BaseModel):
    name: str = Field(default="My Knowledge Base", max_length=255)
    guidelines: str = Field(default="", max_length=50000)
    frequently_used_phrases: str = Field(default="", max_length=50000)
    custom_instructions: str = Field(default="", max_length=50000)
    examples: str = Field(default="", max_length=50000)
    enabled: bool = Field(default=True)


class KnowledgeBaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    guidelines: str
    frequently_used_phrases: str
    custom_instructions: str
    examples: str
    enabled: bool
    created_at: datetime
    updated_at: datetime