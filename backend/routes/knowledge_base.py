"""Knowledge Base endpoints - store user-defined guidelines, example replies,
frequently used phrases and custom instructions that guide AI reply generation.
Local storage only; never credentials.
"""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.knowledge_base import KnowledgeBase
from backend.schemas.knowledge_base import KnowledgeBaseOut, KnowledgeBaseUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

DEFAULT_KB_NAME = "My Knowledge Base"


def _ensure_singleton(db: Session) -> KnowledgeBase:
    """Return the single knowledge base row, creating one if needed."""
    row = db.query(KnowledgeBase).order_by(KnowledgeBase.id).first()
    if row is None:
        row = KnowledgeBase(name=DEFAULT_KB_NAME, enabled=True)
        db.add(row)
        db.commit()
        db.refresh(row)
        logger.info("Default knowledge base created: %r", row.name)
    return row


@router.get("", response_model=KnowledgeBaseOut)
def get_knowledge_base(db: Session = Depends(get_db)):
    return _ensure_singleton(db)


@router.put("", response_model=KnowledgeBaseOut)
def update_knowledge_base(payload: KnowledgeBaseUpdate, db: Session = Depends(get_db)):
    row = _ensure_singleton(db)
    row.name = payload.name.strip() or DEFAULT_KB_NAME
    row.guidelines = payload.guidelines
    row.frequently_used_phrases = payload.frequently_used_phrases
    row.custom_instructions = payload.custom_instructions
    row.examples = payload.examples
    row.enabled = payload.enabled
    db.commit()
    db.refresh(row)
    logger.info("Knowledge base updated: %r (enabled=%s)", row.name, row.enabled)
    return row


@router.post("/reset", response_model=KnowledgeBaseOut)
def reset_knowledge_base(db: Session = Depends(get_db)):
    """Reset the knowledge base to a clean, empty default state."""
    row = _ensure_singleton(db)
    row.name = DEFAULT_KB_NAME
    row.guidelines = ""
    row.frequently_used_phrases = ""
    row.custom_instructions = ""
    row.examples = ""
    row.enabled = True
    db.commit()
    db.refresh(row)
    logger.info("Knowledge base reset to default")
    return row