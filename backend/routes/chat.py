"""Chat endpoints: generate, improve, check replies.

No send/submit endpoints exist here. Ensure that stays true.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas.chat import (
    ChatContext,
    GenerateResponse,
    ImproveRequest,
    ImproveResponse,
    ReplyCheckRequest,
    ReplyCheckResult,
)
from backend.services.ai_service import AIError, _current_model, create_ai_service
from backend.services.reply_checker import check_reply
from backend.services.similarity import find_most_similar

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

ai_service = create_ai_service()


def _char_count(text: str) -> int:
    return len(text)


def _word_count(text: str) -> int:
    return len(text.split())


@router.post("/generate", response_model=GenerateResponse)
def generate_replies(payload: ChatContext, db: Session = Depends(get_db)):
    """Generate distinct AI reply suggestions for the given conversation context."""
    try:
        suggestions = ai_service.generate_replies(payload.context, payload.tone, payload.suggestion_count)
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    # Run similarity + quality checks on each suggestion.
    saved_recent: list[str] = []
    warnings: list[str] = []
    for s in suggestions:
        similar, score, match = find_most_similar(s, saved_recent)
        if similar:
            warnings.append("⚠ Similar wording detected. Consider generating a more original response.")
        saved_recent.append(s)
        verdict = check_reply(s, [])
        for w in verdict["warnings"]:
            warnings.append(w)

    return GenerateResponse(
        suggestions=suggestions,
        warnings=list(dict.fromkeys(warnings)),
        char_count=_char_count(suggestions[0]) if suggestions else 0,
        word_count=_word_count(suggestions[0]) if suggestions else 0,
        model=_current_model(ai_service.settings),
    )


@router.post("/improve", response_model=ImproveResponse)
def improve_reply(payload: ImproveRequest):
    """Rewrite/improve a single reply without inventing new facts."""
    try:
        improved = ai_service.improve_reply(payload.reply, payload.instruction, payload.tone)
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    return ImproveResponse(reply=improved, char_count=_char_count(improved), word_count=_word_count(improved))


@router.post("/check", response_model=ReplyCheckResult)
def check_reply_endpoint(payload: ReplyCheckRequest):
    """Apply rule-based quality and similarity checks to a reply."""
    verdict = check_reply(payload.reply, payload.recent_replies)
    return ReplyCheckResult(
        flags=verdict["flags"],
        warnings=verdict["warnings"],
        similar=verdict["similar"],
        similarity_score=verdict["similarity_score"],
        passes=verdict["passes"],
    )