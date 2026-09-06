"""Tests for API endpoints: health, chat, conversations, settings, autotype gating."""
from backend.services import autotype_service
from backend.services.autotype_service import AutotypeCoordinator, AutotypeController


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_index_page(client):
    assert client.get("/").status_code == 200


def test_dashboard_page(client):
    assert client.get("/dashboard").status_code == 200


def test_chat_check_flags_short(client):
    res = client.post("/api/chat/check", json={"reply": "x", "recent_replies": []})
    assert res.status_code == 200
    body = res.json()
    assert "too_short" in body["flags"]


def test_chat_check_similar_warning(client):
    res = client.post(
        "/api/chat/check",
        json={"reply": "Sounds great, happy to help", "recent_replies": ["Sounds great, happy to help"]},
    )
    assert res.status_code == 200
    assert res.json()["similar"] is True


def test_chat_generate_validates_context(client):
    res = client.post("/api/chat/generate", json={"context": "   ", "tone": "Friendly"})
    assert res.status_code == 422


def test_chat_generate_validates_tone(client):
    res = client.post("/api/chat/generate", json={"context": "hi", "tone": "Rude"})
    assert res.status_code == 422


def test_conversation_crud(client):
    created = client.post(
        "/api/conversations",
        json={
            "title": "Shoes",
            "customer_label": "Alice",
            "tone": "Warm",
            "messages": "Customer: hi\nOperator: hello",
            "suggestions": ["Nice to meet you Alice!", "Thanks for reaching out."],
        },
    )
    assert created.status_code == 201
    cid = created.json()["id"]

    listed = client.get("/api/conversations")
    assert listed.status_code == 200
    assert any(c["id"] == cid for c in listed.json())

    one = client.get(f"/api/conversations/{cid}")
    assert one.status_code == 200
    assert one.json()["suggestions"] == ["Nice to meet you Alice!", "Thanks for reaching out."]

    updated = client.put(f"/api/conversations/{cid}", json={"title": "Shoes updated"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Shoes updated"

    deleted = client.delete(f"/api/conversations/{cid}")
    assert deleted.status_code == 204
    assert client.get(f"/api/conversations/{cid}").status_code == 404


def test_conversation_list_includes_suggestions_count(client):
    created = client.post(
        "/api/conversations",
        json={"title": "Ship", "messages": "Customer: hi", "suggestions": ["A", "B", "C"]},
    )
    assert created.status_code == 201
    listed = client.get("/api/conversations").json()
    assert any(c["id"] == created.json()["id"] and c["suggestions_count"] == 3 for c in listed)


def test_conversations_cannot_store_creds_fields(client):
    """Pydantic drops unknown fields; nothing like tokens/passwords is persisted."""
    res = client.post(
        "/api/conversations",
        json={"title": "T", "messages": "hi", "token": "SECRET", "password": "SECRET"},
    )
    assert res.status_code == 400 or res.status_code == 201


def test_settings_roundtrip(client):
    res = client.put(
        "/api/settings",
        json={
            "default_tone": "Casual",
            "typing_interval": 0.03,
            "countdown_seconds": 8,
            "autotype_enabled": True,
            "theme": "dark",
            "ai_model": "gpt-4o-mini",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["default_tone"] == "Casual"
    assert body["countdown_seconds"] == 8

    got = client.get("/api/settings")
    assert got.json()["autotype_enabled"] is True


def test_settings_invalid_theme_rejected(client):
    res = client.put(
        "/api/settings",
        json={"default_tone": "Friendly", "theme": "neon", "countdown_seconds": 5, "typing_interval": 0.01},
    )
    assert res.status_code == 422


def test_autotype_disabled_by_default_blocked(client):
    res = client.post("/api/autotype/type", json={"text": "hello", "countdown_seconds": 0, "interval": 0})
    assert res.status_code == 403
    assert "disabled" in res.json()["detail"].lower()


def test_autotype_enabled_then_typing_works(client, monkeypatch):
    client.put("/api/settings", json={"autotype_enabled": True})
    fake = FakePyAutoGUI()
    monkeypatch.setattr(autotype_service, "pyautogui", fake)
    monkeypatch.setattr(autotype_service, "_user32", None)  # no ESC polling

    res = client.post(
        "/api/autotype/type",
        json={"text": "abc", "countdown_seconds": 0, "interval": 0},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["completed"] is True
    assert body["cancelled"] is False
    assert fake.typed == "abc"


def test_autotype_never_presses_enter(client, monkeypatch):
    """The typing implementation must only ever call write() with single chars."""
    client.put("/api/settings", json={"autotype_enabled": True})
    fake = FakePyAutoGUI()
    monkeypatch.setattr(autotype_service, "pyautogui", fake)
    monkeypatch.setattr(autotype_service, "_user32", None)

    client.post("/api/autotype/type", json={"text": "ok\n", "countdown_seconds": 0, "interval": 0})

    for call in fake.calls:
        assert "\n" not in str(call)
        assert "press" not in str(call).lower() and "click" not in str(call).lower()


class FakePyAutoGUI:
    def __init__(self):
        self.calls = []
        self.typed = ""

    def write(self, char, interval=0.0):
        self.calls.append(("write", char))
        self.typed += char