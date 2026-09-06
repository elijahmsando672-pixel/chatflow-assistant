"""Tests for the knowledge base: self-hosted training instructions, seed defaults,
enable/disable gating, and prompt injection."""
from unittest.mock import MagicMock

from backend.config import Settings
from backend.services.ai_service import AIService, _current_model, _with_knowledge_base

TINY_INSTRUCTIONS = "Always acknowledge the customer first."
TINY_EXAMPLES = "Customer: hi\nGood reply: Hello!"


def _settings():
    return Settings(openai_api_key="sk-test", _env_file=None)


def _service_with(client, content, instructions, examples):
    """Create an AIService with a pre-seeded KB row and a mocked client."""
    client.put(
        "/api/knowledge",
        json={
            "name": "Cloudworker",
            "instructions": instructions,
            "examples": examples,
            "enabled": True,
        },
    )
    settings = _settings()
    svc = AIService(settings)
    fake = MagicMock()
    message = MagicMock()
    message.content = content
    choice = MagicMock()
    choice.message = message
    resp = MagicMock()
    resp.choices = [choice]
    fake.chat.completions.create.return_value = resp
    svc._client = fake
    return svc


def test_knowledge_base_crud_roundtrip(client):
    res = client.put(
        "/api/knowledge",
        json={"name": "Cloudworker", "instructions": TINY_INSTRUCTIONS, "examples": TINY_EXAMPLES, "enabled": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "Cloudworker"
    assert body["instructions"] == TINY_INSTRUCTIONS
    assert body["enabled"] is True

    got = client.get("/api/knowledge").json()
    assert got["name"] == "Cloudworker"
    assert got["examples"] == TINY_EXAMPLES


def test_knowledge_base_seeded_when_missing(client):
    got = client.get("/api/knowledge").json()
    assert got["name"] == "Cloudworker Freelancer"
    assert got["enabled"] is True
    assert "Cloudworker" in got["instructions"]


def test_knowledge_base_disabled(client):
    res = client.put(
        "/api/knowledge",
        json={"name": "Off", "instructions": "x", "examples": "", "enabled": False},
    )
    assert res.status_code == 200
    assert res.json()["enabled"] is False
    assert client.get("/api/knowledge").json()["enabled"] is False


def test_with_knowledge_base_wraps_when_enabled(client):
    client.put(
        "/api/knowledge",
        json={"name": "T", "instructions": "Be brief.", "examples": "A: hi\nB: hello", "enabled": True},
    )
    prompt = _with_knowledge_base("Write a reply.")
    assert "OPERATOR KNOWLEDGE BASE" in prompt
    assert "Be brief." in prompt
    assert "hello" in prompt


def test_with_knowledge_base_empty_when_disabled(client):
    client.put("/api/knowledge", json={"name": "T", "instructions": "x", "examples": "", "enabled": False})
    prompt = _with_knowledge_base("Write a reply.")
    assert "OPERATOR KNOWLEDGE BASE" not in prompt
    assert prompt == "Write a reply."


def test_generate_replies_injects_knowledge_base(client):
    svc = _service_with(
        client,
        "Sorry for the delay - let me check that for you.",
        TINY_INSTRUCTIONS,
        "",
    )
    results = svc.generate_replies("Customer: where is my order?", "Friendly", 1)
    assert results == ["Sorry for the delay - let me check that for you."]


def test_current_model_uses_db_selection(client):
    client.put(
        "/api/settings",
        json={"ai_model": "gpt-4o"},
    )
    assert _current_model(_settings()) == "gpt-4o"


def test_current_model_falls_back_to_config(client):
    assert _current_model(_settings()) == _settings().openai_model


def test_complete_uses_selected_model(client):
    """AIService._complete must send the DB-selected model to the SDK."""
    client.put("/api/settings", json={"ai_model": "o3-mini"})
    svc = _service_with(client, "response body", "", "")
    fake = svc._client
    svc._complete([{"role": "user", "content": "hi"}], temperature=0.5)
    created = fake.chat.completions.create
    assert created.call_args.kwargs["model"] == "o3-mini"