"""Conversation history CRUD endpoints. Local storage only.
Includes search and export functionality. Never stores credentials, tokens,
cookies or account data. Moderation verdicts for the context and every saved
suggestion are stored locally alongside each conversation.
"""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.conversation import Conversation
from backend.models.moderation import ModerationRecord
from backend.schemas.settings import (
    ConversationCreate,
    ConversationListItem,
    ConversationOut,
    ConversationUpdate,
)
from backend.services.moderation import classify, store_moderation_record

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _moderation_for_conv(db: Session, conversation_id: int) -> list[ModerationRecord]:
    return (
        db.query(ModerationRecord)
        .filter(ModerationRecord.conversation_id == conversation_id)
        .order_by(ModerationRecord.id)
        .all()
    )


def _clear_moderation(db: Session, conversation_id: int) -> None:
    (db.query(ModerationRecord).filter(ModerationRecord.conversation_id == conversation_id).delete())


def _to_out(db: Session, conv: Conversation) -> ConversationOut:
    try:
        suggestions = json.loads(conv.suggestions_json or "[]")
    except json.JSONDecodeError:
        suggestions = []
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        customer_label=conv.customer_label,
        tone=conv.tone,
        messages=conv.messages,
        suggestions=suggestions,
        created_at=conv.created_at,
        moderation_results=_moderation_for_conv(db, conv.id),
    )


@router.get("/search", response_model=list[ConversationListItem])
def search_conversations(q: str = Query(default="", min_length=0, max_length=500), db: Session = Depends(get_db)):
    """Search conversations by title or message content."""
    query = db.query(Conversation).order_by(Conversation.created_at.desc())
    if q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            (Conversation.title.ilike(pattern)) | (Conversation.messages.ilike(pattern))
        )
    items = query.all()
    result = []
    for conv in items:
        try:
            count = len(json.loads(conv.suggestions_json or "[]"))
        except json.JSONDecodeError:
            count = 0
        result.append(
            ConversationListItem(
                id=conv.id,
                title=conv.title,
                customer_label=conv.customer_label,
                created_at=conv.created_at,
                suggestions_count=count,
            )
        )
    return result


@router.get("", response_model=list[ConversationListItem])
def list_conversations(db: Session = Depends(get_db)):
    items = db.query(Conversation).order_by(Conversation.created_at.desc()).all()
    result = []
    for conv in items:
        try:
            count = len(json.loads(conv.suggestions_json or "[]"))
        except json.JSONDecodeError:
            count = 0
        result.append(
            ConversationListItem(
                id=conv.id,
                title=conv.title,
                customer_label=conv.customer_label,
                created_at=conv.created_at,
                suggestions_count=count,
            )
        )
    return result


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return _to_out(db, conv)


@router.get("/{conversation_id}/export")
def export_conversation(conversation_id: int, db: Session = Depends(get_db)):
    """Export a conversation as structured JSON text."""
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    suggestions = []
    try:
        suggestions = json.loads(conv.suggestions_json or "[]")
    except json.JSONDecodeError:
        pass
    return {
        "id": conv.id,
        "title": conv.title,
        "customer_label": conv.customer_label,
        "tone": conv.tone,
        "messages": conv.messages,
        "suggestions": suggestions,
        "moderation_results": [
            {
                "category": r.category,
                "severity": r.severity,
                "action": r.action,
                "reason": r.reason,
                "content_type": r.content_type,
                "timestamp": r.created_at.isoformat() if r.created_at else None,
            }
            for r in _moderation_for_conv(db, conv.id)
        ],
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
    }


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(payload: ConversationCreate, db: Session = Depends(get_db)):
    conv = Conversation(
        title=payload.title.strip() or "Untitled conversation",
        customer_label=payload.customer_label.strip() or "Customer",
        tone=payload.tone,
        messages=payload.messages,
        suggestions_json=json.dumps(payload.suggestions),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    # Store moderation verdicts locally alongside the history.
    store_moderation_record(db, conv.id, "context", classify(payload.messages))
    for i, suggestion in enumerate(payload.suggestions):
        store_moderation_record(db, conv.id, f"reply_{i + 1}", classify(suggestion))
    db.commit()
    return _to_out(db, conv)


@router.put("/{conversation_id}", response_model=ConversationOut)
def update_conversation(conversation_id: int, payload: ConversationUpdate, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if payload.title is not None:
        conv.title = payload.title.strip() or conv.title
    if payload.customer_label is not None:
        conv.customer_label = payload.customer_label.strip() or conv.customer_label
    if payload.suggestions is not None:
        conv.suggestions_json = json.dumps(payload.suggestions)
        # Recompute moderation verdicts for the new suggestions.
        _clear_moderation(db, conv.id)
        store_moderation_record(db, conv.id, "context", classify(conv.messages))
        for i, suggestion in enumerate(payload.suggestions):
            store_moderation_record(db, conv.id, f"reply_{i + 1}", classify(suggestion))
    db.commit()
    db.refresh(conv)
    return _to_out(db, conv)


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _clear_moderation(db, conversation_id)
    db.delete(conv)
    db.commit()


@router.delete("")
def clear_all_conversations(db: Session = Depends(get_db)):
    """Delete all conversations."""
    count = db.query(Conversation).delete()
    db.query(ModerationRecord).delete()
    db.commit()
    return {"deleted": count}