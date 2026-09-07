"""Moderation endpoints: check arbitrary text and list stored verdicts.

These endpoints never send, submit or type anything - they only classify and
read back locally stored results.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.moderation import ModerationRecord
from backend.schemas.moderation import (
    ModerationCheckRequest,
    ModerationRecordOut,
    ModerationResult,
)
from backend.services.moderation import classify

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/moderation", tags=["moderation"])


@router.post("/check", response_model=ModerationResult)
def check_text(payload: ModerationCheckRequest):
    """Classify arbitrary text and return the moderation verdict."""
    verdict = classify(payload.text)
    return ModerationResult(**verdict.to_dict())


@router.get("", response_model=list[ModerationRecordOut])
def list_records(db: Session = Depends(get_db)):
    """List locally stored moderation results (most recent first)."""
    return db.query(ModerationRecord).order_by(ModerationRecord.created_at.desc()).limit(200).all()


@router.get("/conversations/{conversation_id}", response_model=list[ModerationRecordOut])
def records_for_conversation(conversation_id: int, db: Session = Depends(get_db)):
    """List moderation results stored against a saved conversation."""
    records = (
        db.query(ModerationRecord)
        .filter(ModerationRecord.conversation_id == conversation_id)
        .order_by(ModerationRecord.id)
        .all()
    )
    return records