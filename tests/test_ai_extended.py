"""Tests for the expanded AI generation controls: response length, modifiers,
improvement modes, and validation of the new fields."""
from unittest.mock import MagicMock

import pytest

from backend.config import Settings
from backend.schemas.chat import ChatContext, ImproveRequest, TONES
from backend.services.ai_service import AIService


def make_service(content: str) -> AIService:
    settings = Settings(openai_api_key="sk-test", _env_file=None)
    svc = AIService(settings)
    svc._client = MagicMock()
    message = MagicMock()
    message.content = content
    choice = MagicMock()
    choice.message = message
    resp = MagicMock()
    resp.choices = [choice]
    svc._client.chat.completions.create.return_value = resp
    return svc


def test_tones_include_new_natural_concise():
    assert "Natural" in TONES
    assert "Concise" in TONES
    assert "Friendly" in TONES
    assert "Professional" in TONES


def test_chat_context_accepts_valid_controls():
    ctx = ChatContext(context="Customer: hello", tone="Natural", response_length="Short", modifier="more_polite")
    assert ctx.tone == "Natural"
    assert ctx.response_length == "Short"
    assert ctx.modifier == "more_polite"


def test_chat_context_rejects_invalid_length():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ChatContext(context="hi", tone="Friendly", response_length="Tiny")


def test_chat_context_rejects_invalid_modifier():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ChatContext(context="hi", tone="Friendly", modifier="aggressive")


def test_chat_context_accepts_backcompat_tones():
    from pydantic import ValidationError
    try:
        ctx = ChatContext(context="hi", tone="Short")
        assert ctx.tone == "Short"
    except ValidationError:
        pytest.fail("Back-compat tone 'Short' should be accepted")


def test_improve_request_valid_modes():
    for mode in ["more_natural", "shorter", "longer", "friendlier", "more_professional",
                 "fix_grammar", "improve_clarity", "remove_repetition", "less_robotic"]:
        req = ImproveRequest(reply="Hello there!", tone="Friendly", mode=mode)
        assert req.mode == mode


def test_improve_request_rejects_invalid_mode():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ImproveRequest(reply="Hello", tone="Friendly", mode="quantum")


def test_improve_endpoint_mode_more_natural(client):
    """The improve endpoint should accept a mode and return improved text."""
    from unittest.mock import patch
    with patch("backend.routes.chat.ai_service") as mock_svc:
        mock_svc.improve_reply.return_value = "Thanks for reaching out! How can I help today?"
        mock_svc.settings = Settings(openai_api_key="sk-test", openai_model="gpt-4o-mini", _env_file=None)
        res = client.post(
            "/api/chat/improve",
            json={"reply": "Thanks. How can I help?", "tone": "Friendly", "mode": "more_natural"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["reply"] == "Thanks for reaching out! How can I help today?"
        # The improved text should not be auto-sent anywhere.
        assert "sent" not in body.get("message", "").lower()


def test_generate_accepts_controls(client):
    """Generate endpoint should accept the new control fields."""
    from unittest.mock import patch
    with patch("backend.routes.chat.ai_service") as mock_svc:
        mock_svc.generate_replies.return_value = [
            "That sounds great!",
            "Happy to hear that!",
        ]
        mock_svc.settings = Settings(openai_api_key="sk-test", openai_model="gpt-4o-mini", _env_file=None)
        res = client.post(
            "/api/chat/generate",
            json={
                "context": "Customer: my order is late",
                "tone": "Professional",
                "response_length": "Medium",
                "modifier": "more_polite",
                "suggestion_count": 2,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["suggestions"]) == 2
        assert body["model"] == "gpt-4o-mini"