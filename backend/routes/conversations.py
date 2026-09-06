"""Conversation history CRUD endpoints. Local storage only."""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.conversation import Conversation
from backend.schemas.settings import (
    ConversationCreate,
    ConversationListItem,
    ConversationOut,
    ConversationUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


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
    return _to_out(conv)


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return _to_out(conv)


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
    db.commit()
    db.refresh(conv)
    return _to_out(conv)


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()


def _to_out(conv: Conversation) -> ConversationOut:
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
    )