"""Tests for the AI service: validation, error handling, reply extraction."""
from unittest.mock import MagicMock

import pytest

from backend.config import Settings
from backend.services.ai_service import AIError, AIService


class FakeCompletions:
    def __init__(self, content: str):
        self.content = content

    def create(self, *args, **kwargs):
        message = MagicMock()
        message.content = self.content
        choice = MagicMock()
        choice.message = message
        resp = MagicMock()
        resp.choices = [choice]
        return resp


def make_settings(api_key="sk-test"):
    return Settings(
        openai_api_key=api_key,
        openai_model="gpt-4o-mini",
        _env_file=None,
    )


def make_service(content: str, api_key="sk-test") -> AIService:
    settings = make_settings(api_key)
    svc = AIService(settings)
    svc._client = MagicMock()
    svc._client.chat.completions = FakeCompletions(content)
    return svc


def test_missing_api_key_raises_clear_error():
    svc = AIService(make_settings(api_key=""))
    with pytest.raises(AIError) as exc:
        svc.generate_replies("Hi there!", "Friendly")
    assert "API key" in str(exc.value)


def test_generate_replies_parses_separator():
    content = (
        "Sounds great, glad you had fun!\n__SEPARATOR__\n"
        "Nice, that sounds like a relaxing weekend.\n__SEPARATOR__\n"
        "Glad to hear it! What else did you get up to?"
    )
    svc = make_service(content)
    results = svc.generate_replies("Customer: nice weekend?", "Friendly", 3)
    assert len(results) == 3
    assert results[0].startswith("Sounds great")
    assert "SEPARATOR" not in "".join(results)


def test_generate_replies_limits_count():
    content = "One\n__SEPARATOR__\nTwo\n__SEPARATOR__\nThree\n__SEPARATOR__\nFour"
    svc = make_service(content)
    results = svc.generate_replies("ctx", "Warm", count=3)
    assert len(results) == 3


def test_generate_replies_raises_when_empty_result():
    svc = make_service("   \n")
    with pytest.raises(AIError):
        svc.generate_replies("ctx", "Casual")


def test_improve_reply_returns_text():
    svc = make_service("That is lovely to hear!")
    assert svc.improve_reply("Cool.", "be warmer", "Warm") == "That is lovely to hear!"


def test_generate_alternatives_returns_list():
    content = "Option one\n__SEPARATOR__\nOption two"
    svc = make_service(content)
    alts = svc.generate_alternatives("Nice one", "Friendly", 2)
    assert len(alts) == 2


def test_ai_error_does_not_leak_key():
    settings = make_settings()
    svc = AIService(settings)
    svc._client = MagicMock()
    svc._client.chat.completions.create.side_effect = RuntimeError("boom")
    with pytest.raises(AIError) as exc:
        svc.improve_reply("text", "warm", "Warm")
    assert "boom" not in str(exc.value)
    assert "API key" in str(exc.value) or "AI request failed" in str(exc.value)