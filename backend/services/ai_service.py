"""AIService - provider-agnostic abstraction over the OpenAI SDK.

Kept separate from API routes so an alternative provider can be dropped in
later. The service is called synchronously from routes; generation is
read-only and NEVER sends/submits anything.
"""
from __future__ import annotations

import logging
from typing import Any

from openai import OpenAI

from backend.config import Settings, get_settings

logger = logging.getLogger(__name__)

# System prompt establishes the human-in-the-loop boundary for the model.
_SYSTEM_PROMPT = (
    "You are a writing assistant that helps a human customer-support operator "
    "draft a reply to a customer conversation. "
    "The human operator reviews and sends every message themselves. "
    "NEVER claim to be human, never pretend you sent something, NEVER add "
    "instructions to actually send, submit, click or press Enter. "
    "Do not invent facts or personal details about the operator. "
    "Respond with the suggested reply text only."
)

_GENERATE_TEMPLATE = (
    "Here is the recent conversation context:\n\n{context}\n\n"
    "Write {count} distinct, natural {tone} reply suggestions the operator could "
    "send as the next message. Each suggestion must be a single plain-text block. "
    "Do NOT include labels, numbering, quotes or markdown. "
    "Separate suggestions with exactly the marker line: __SEPARATOR__"
)

_IMPROVE_TEMPLATE = (
    "Rewrite the operator's reply below to make it {tone}, keeping the meaning and "
    "any facts the operator supplied. Do not invent new facts. Output only the "
    "rewritten reply text. Reply to improve:\n\n{reply}"
    "\n\nUser instruction: {instruction}"
)

_ALTERNATIVES_TEMPLATE = (
    "Provide {count} alternative phrasings for this reply. Keep the same meaning "
    "and tone ({tone}). Output plain text only, separated by __SEPARATOR__.\n\n{reply}"
)


class AIError(Exception):
    """Raised when AI generation fails for a user-facing reason."""


class AIService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: OpenAI | None = None

    def _get_client(self) -> OpenAI:
        if self._client is None:
            if not self.settings.openai_api_key:
                raise AIError(
                    "Missing OpenAI API key. Add OPENAI_API_KEY to your .env "
                    "file (see .env.example)."
                )
            self._client = OpenAI(
                api_key=self.settings.openai_api_key,
                base_url=self.settings.openai_base_url or None,
            )
        return self._client

    def _complete(self, messages: list[dict[str, str]], temperature: float = 0.8) -> str:
        try:
            client = self._get_client()
            model = _current_model(self.settings)
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=500,
            )
            content = resp.choices[0].message.content or ""
            return content.strip()
        except AIError:
            raise
        except Exception as exc:  # noqa: BLE001 - mapped to user-facing error
            logger.debug("AI call failed: %s", exc)
            raise AIError(f"AI request failed. Check your network connection, API key and model. ({type(exc).__name__})")

    def generate_replies(self, context: str, tone: str, count: int = 3) -> list[str]:
        """Return a list of distinct reply suggestions for a conversation context."""
        user_prompt = _GENERATE_TEMPLATE.format(context=context, count=count, tone=tone.lower())
        user_prompt = _with_knowledge_base(user_prompt)
        raw = self._complete(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
        )
        suggestions = _split_by_separator(raw)
        # Trim to requested count; drop empty entries.
        suggestions = [s for s in suggestions if s.strip()][:count]
        if not suggestions:
            raise AIError("The AI returned no usable suggestions. Please try again.")
        return suggestions

    def generate_alternatives(self, reply: str, tone: str, count: int = 3) -> list[str]:
        """Rephrase an existing reply into alternative versions."""
        user_prompt = _ALTERNATIVES_TEMPLATE.format(reply=reply, tone=tone.lower(), count=count)
        user_prompt = _with_knowledge_base(user_prompt)
        raw = self._complete(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.9,
        )
        alternatives = [a for a in _split_by_separator(raw) if a.strip()][:count]
        if not alternatives:
            raise AIError("The AI returned no alternatives. Please try again.")
        return alternatives

    def improve_reply(self, reply: str, instruction: str, tone: str) -> str:
        """Rewrite/improve a single reply according to instruction and tone."""
        user_prompt = _IMPROVE_TEMPLATE.format(reply=reply, tone=tone.lower(), instruction=instruction)
        user_prompt = _with_knowledge_base(user_prompt)
        improved = self._complete(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.6,
        )
        return improved if improved else reply


def _split_by_separator(raw: str) -> list[str]:
    """Split raw model output on the __SEPARATOR__ marker, tolerant of variants."""
    import re

    parts = re.split(r"\s*__SEPARATOR__\s*", raw)
    return [p.strip() for p in parts if p.strip()]


def _current_model(default_settings: Settings) -> str:
    """Return the model selected in the UI Settings (DB), falling back to config."""
    from backend.models.settings import Settings as SettingsModel
    from backend.database import SessionLocal

    try:
        with SessionLocal() as db:
            row = db.query(SettingsModel).order_by(SettingsModel.id).first()
            if row and row.ai_model and row.ai_model.strip():
                return row.ai_model.strip()
    except Exception:  # pragma: no cover - never block generation on a DB read
        pass
    return default_settings.openai_model


def _load_knowledge_base() -> str:
    """Return the active knowledge base text (instructions + examples) to inject
    into AI prompts, or an empty string if disabled/none.
    """
    from backend.models.knowledge_base import KnowledgeBase
    from backend.database import SessionLocal

    try:
        with SessionLocal() as db:
            row = db.query(KnowledgeBase).order_by(KnowledgeBase.id).first()
            if not row or not row.enabled:
                return ""
            parts = []
            if row.instructions.strip():
                parts.append("Follow these operator-defined instructions for every reply:")
                parts.append(row.instructions.strip())
            if row.examples.strip():
                parts.append("Use the following examples as a style guide for tone and content:")
                parts.append(row.examples.strip())
            return "\n\n".join(parts).strip()
    except Exception:  # pragma: no cover - never block generation on KB load failure
        return ""


def _with_knowledge_base(user_prompt: str) -> str:
    kb = _load_knowledge_base()
    if not kb:
        return user_prompt
    return f"{user_prompt}\n\n--- OPERATOR KNOWLEDGE BASE ---\n{kb}\n--- END KNOWLEDGE BASE ---"


def create_ai_service(settings: Settings | None = None) -> AIService:
    return AIService(settings)