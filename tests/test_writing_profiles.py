"""Tests for WritingProfile CRUD, activation, duplication, and reset."""


def test_create_profile(client):
    res = client.post(
        "/api/profiles",
        json={
            "name": "Support Agent",
            "role": "Customer support",
            "description": "Handles general inquiries",
            "communication_style": "professional",
            "preferred_tone": "Professional",
            "topics_can_discuss": "Billing, shipping",
            "topics_to_avoid": "Legal advice",
            "custom_instructions": "Always be polite.",
            "example_replies": "Customer: hi\nReply: Hello!",
            "greeting_preference": "Good morning!",
            "closing_preference": "Best regards",
            "min_reply_length": 20,
            "max_reply_length": 400,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Support Agent"
    assert body["is_active"] is True  # first profile becomes active


def test_list_profiles(client):
    client.post("/api/profiles", json={"name": "Agent A"})
    client.post("/api/profiles", json={"name": "Agent B"})
    res = client.get("/api/profiles")
    assert res.status_code == 200
    body = res.json()
    assert len(body) == 2
    assert all("name" in p for p in body)


def test_get_profile(client):
    created = client.post("/api/profiles", json={"name": "Agent A"})
    pid = created.json()["id"]
    res = client.get(f"/api/profiles/{pid}")
    assert res.status_code == 200
    assert res.json()["name"] == "Agent A"


def test_get_active_profile(client):
    client.post("/api/profiles", json={"name": "Agent A"})
    client.post("/api/profiles", json={"name": "Agent B"})
    res = client.get("/api/profiles/active")
    assert res.status_code == 200
    assert res.json()["name"] == "Agent A"  # first created is active


def test_update_profile(client):
    created = client.post("/api/profiles", json={"name": "Agent A"})
    pid = created.json()["id"]
    res = client.put(f"/api/profiles/{pid}", json={"name": "Agent A2", "role": "Senior support"})
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "Agent A2"
    assert body["role"] == "Senior support"


def test_delete_profile(client):
    created = client.post("/api/profiles", json={"name": "Agent A"})
    pid = created.json()["id"]
    res = client.delete(f"/api/profiles/{pid}")
    assert res.status_code == 204
    assert client.get(f"/api/profiles/{pid}").status_code == 404


def test_duplicate_profile(client):
    created = client.post("/api/profiles", json={"name": "Agent A", "role": "Support"})
    pid = created.json()["id"]
    res = client.post(f"/api/profiles/{pid}/duplicate")
    assert res.status_code == 201
    dup = res.json()
    assert dup["name"] == "Agent A (Copy)"
    assert dup["role"] == "Support"
    assert dup["is_active"] is False


def test_duplicate_profile_unique_names(client):
    created = client.post("/api/profiles", json={"name": "Agent A"})
    pid = created.json()["id"]
    client.post(f"/api/profiles/{pid}/duplicate")
    second = client.post(f"/api/profiles/{pid}/duplicate")
    assert second.json()["name"] == "Agent A (Copy 2)"


def test_activate_profile(client):
    a = client.post("/api/profiles", json={"name": "Agent A"}).json()
    b = client.post("/api/profiles", json={"name": "Agent B"}).json()
    assert a["is_active"] is True
    assert b["is_active"] is False

    res = client.post(f"/api/profiles/{b['id']}/activate")
    assert res.status_code == 200
    assert res.json()["is_active"] is True

    # Only one can be active: A must now be inactive.
    profiles = client.get("/api/profiles").json()
    active = [p for p in profiles if p["is_active"]]
    assert len(active) == 1
    assert active[0]["id"] == b["id"]


def test_activate_already_active_is_noop(client):
    a = client.post("/api/profiles", json={"name": "Agent A"}).json()
    res = client.post(f"/api/profiles/{a['id']}/activate")
    assert res.json()["is_active"] is True


def test_reset_profile(client):
    created = client.post(
        "/api/profiles",
        json={"name": "My Profile", "custom_instructions": "Custom stuff", "greeting_preference": "Hey!"},
    ).json()
    pid = created["id"]
    res = client.post(f"/api/profiles/{pid}/reset")
    assert res.status_code == 200
    body = res.json()
    assert body["custom_instructions"]  # has default instructions
    assert "Cloudworker" not in body["custom_instructions"]  # no Cloudworker bias
    assert "Negotiate" not in body["custom_instructions"]


def test_duplicate_name_rejected(client):
    client.post("/api/profiles", json={"name": "Agent A"})
    res = client.post("/api/profiles", json={"name": "Agent A"})
    assert res.status_code == 400


def test_default_profile_created_when_no_profiles(client):
    res = client.get("/api/profiles/active")
    assert res.status_code == 200
    body = res.json()
    assert "Cloudworker" not in body["name"]
    assert body["is_active"] is True


def test_delete_active_profile_promotes_next(client):
    a = client.post("/api/profiles", json={"name": "Agent A"}).json()
    b = client.post("/api/profiles", json={"name": "Agent B"}).json()
    assert a["is_active"] is True

    client.delete(f"/api/profiles/{a['id']}")
    profiles = client.get("/api/profiles").json()
    active = [p for p in profiles if p["is_active"]]
    assert len(active) == 1
    assert active[0]["id"] == b["id"]


def test_with_writing_profile_empty_without_profiles(client):
    from backend.services.ai_service import _with_writing_profile
    assert _with_writing_profile("Write a reply.") == "Write a reply."


def test_with_writing_profile_injects_active_profile(client):
    from backend.services.ai_service import _with_writing_profile
    client.post(
        "/api/profiles",
        json={"name": "Agent A", "custom_instructions": "No exclamation marks.", "preferred_tone": "Professional"},
    )
    prompt = _with_writing_profile("Write a reply.")
    assert "OPERATOR WRITING PROFILE" in prompt
    assert "No exclamation marks." in prompt
    assert "Agent A" in prompt


def test_with_writing_profile_follows_settings_active_id(client):
    from backend.services.ai_service import _with_writing_profile
    a = client.post("/api/profiles", json={"name": "Agent A"}).json()
    b = client.post(
        "/api/profiles",
        json={"name": "Agent B", "custom_instructions": "Be very formal.", "preferred_tone": "Professional"},
    ).json()
    assert a["is_active"] is True

    client.put("/api/settings", json={"active_profile_id": b["id"]})
    prompt = _with_writing_profile("Write a reply.")
    assert "Be very formal." in prompt
    assert "OPERATOR WRITING PROFILE" in prompt


def test_generate_replies_injects_writing_profile(client):
    """End-to-end: an active writing profile must reach the model prompt."""
    from unittest.mock import MagicMock
    from backend.config import Settings
    from backend.services.ai_service import AIService

    client.post(
        "/api/profiles",
        json={"name": "Formal", "preferred_tone": "Professional", "custom_instructions": "Sign with Best regards."},
    )
    settings = Settings(openai_api_key="sk-test", _env_file=None)
    svc = AIService(settings)
    fake = MagicMock()
    msg = MagicMock()
    msg.content = "Thank you for reaching out."
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    fake.chat.completions.create.return_value = resp
    svc._client = fake

    svc.generate_replies("Customer: hi", "Friendly", 1)
    call_kwargs = fake.chat.completions.create.call_args.kwargs
    user_prompt = call_kwargs["messages"][1]["content"]
    assert "OPERATOR WRITING PROFILE" in user_prompt
    assert "Best regards." in user_prompt
    assert svc.improve_reply("Thanks.", "make warmer", "Warm") != ""