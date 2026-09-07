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
from backend.schemas.moderation import ModerationResult
from backend.services.ai_service import AIError, _current_model, create_ai_service
from backend.services.moderation import classify
from backend.services.reply_checker import check_reply

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

ai_service = create_ai_service()

BLOCKED_MESSAGE = "MessageMate detected potentially unsafe content. Review the conversation manually before responding."


def _char_count(text: str) -> int:
    return len(text)


def _word_count(text: str) -> int:
    return len(text.split())


@router.post("/generate", response_model=GenerateResponse)
def generate_replies(payload: ChatContext, db: Session = Depends(get_db)):
    """Generate distinct AI reply suggestions for the given conversation context.
    Supports optional response length and writing modifier controls.

    Moderation: the incoming context is classified before any AI call, and every
    generated reply is classified before it is returned. Context that is BLOCKED
    never reaches the model (fail-safe); blocked replies are returned flagged so
    the UI can gate copy/autotype on them.
    """
    prompt_context = payload.context
    tone = payload.tone

    # Apply response-length instruction.
    length_hint = ""
    if payload.response_length == "Short":
        length_hint = " Keep each suggestion short and to the point."
    elif payload.response_length == "Long":
        length_hint = " You may write longer, more detailed suggestions."

    # Apply modifier instruction.
    modifier_hint = ""
    modifier_map = {
        "more_engaging": " Make each suggestion more engaging and interactive.",
        "more_direct": " Make each suggestion more direct and to the point.",
        "more_polite": " Make each suggestion more polite and courteous.",
        "more_confident": " Make each suggestion more confident and assured.",
        "more_empathetic": " Make each suggestion more empathetic and understanding.",
    }
    modifier_hint = modifier_map.get(payload.modifier, "")

    # Build composite context with added hints.
    composite = prompt_context + length_hint + modifier_hint

    # ---- Content moderation on the incoming context ----------------------
    context_verdict = classify(composite)
    context_moderation = ModerationResult(**context_verdict.to_dict())
    if context_verdict.action == "BLOCK":
        logger.info(
            "Context blocked from generation (category=%s, action=%s)",
            context_verdict.category,
            context_verdict.action,
        )
        return GenerateResponse(
            suggestions=[],
            warnings=["Generation paused because the conversation requires manual review."],
            char_count=0,
            word_count=0,
            model=_current_model(ai_service.settings),
            context_moderation=context_moderation,
            reply_moderations=[],
            blocked=True,
            blocked_message=BLOCKED_MESSAGE,
        )

    try:
        suggestions = ai_service.generate_replies(composite, tone, payload.suggestion_count)
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    # ---- Content moderation on every generated reply ---------------------
    saved_recent: list[str] = []
    warnings: list[str] = []
    reply_moderations: list[ModerationResult] = []
    from backend.services.similarity import is_similar
    for s in suggestions:
        similar, score, match = is_similar(s, saved_recent)
        if similar:
            warnings.append("Similar wording detected. Consider generating a more original response.")
        saved_recent.append(s)
        verdict = check_reply(s, [])
        for w in verdict["warnings"]:
            warnings.append(w)

        mod = classify(s)
        reply_moderations.append(ModerationResult(**mod.to_dict()))
        if mod.action == "BLOCK":
            warnings.append(
                "A suggestion needs manual review before it can be copied or typed."
            )
            logger.info(
                "Generated reply flagged (category=%s, action=%s)", mod.category, mod.action
            )

    return GenerateResponse(
        suggestions=suggestions,
        warnings=list(dict.fromkeys(warnings)),
        char_count=_char_count(suggestions[0]) if suggestions else 0,
        word_count=_word_count(suggestions[0]) if suggestions else 0,
        model=_current_model(ai_service.settings),
        context_moderation=context_moderation,
        reply_moderations=reply_moderations,
        blocked=False,
    )


@router.post("/improve", response_model=ImproveResponse)
def improve_reply(payload: ImproveRequest):
    """Rewrite/improve a single reply without inventing new facts."""
    instruction = payload.instruction
    if payload.mode:
        mode_instructions = {
            "more_natural": "Make this response more natural and conversational.",
            "shorter": "Make this response shorter and more concise.",
            "longer": "Make this response longer and more detailed.",
            "friendlier": "Make this response friendlier and warmer.",
            "more_professional": "Make this response more professional and formal.",
            "fix_grammar": "Fix any grammar or spelling issues, keeping the same meaning.",
            "improve_clarity": "Improve the clarity and wording of this response.",
            "remove_repetition": "Remove any repeated words or phrases.",
            "less_robotic": "Make this response sound less robotic and more human.",
        }
        instruction = mode_instructions.get(payload.mode, instruction)
    try:
        improved = ai_service.improve_reply(payload.reply, instruction, payload.tone)
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    moderation = ModerationResult(**classify(improved).to_dict())
    return ImproveResponse(
        reply=improved,
        char_count=_char_count(improved),
        word_count=_word_count(improved),
        moderation=moderation,
    )


@router.post("/check", response_model=ReplyCheckResult)
def check_reply_endpoint(payload: ReplyCheckRequest):
    """Apply rule-based quality and similarity checks to a reply, plus moderation."""
    verdict = check_reply(payload.reply, payload.recent_replies)
    moderation = ModerationResult(**classify(payload.reply).to_dict())
    return ReplyCheckResult(
        flags=verdict["flags"],
        warnings=verdict["warnings"],
        similar=verdict["similar"],
        similarity_score=verdict["similarity_score"],
        score=verdict["score"],
        passes=verdict["passes"],
        moderation=moderation,
    )