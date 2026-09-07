"""Tests for the cloud-deployment boundary.

Covers: public /api/health + /api/config, API-key auth gate (X-API-Key and
Bearer), in-memory rate limiting, and AUTOTYPE_MODE=agent forwarding to the
local Windows agent. All are settings-driven no-ops by default, so local
development and the rest of the suite are unaffected.
"""
import pytest
from unittest.mock import MagicMock

from backend import config
from backend.config import Settings


def _patch_settings(monkeypatch, **kwargs):
    """Patch runtime get_settings() (used per-request by deps and routes)."""
    original = config.get_settings()
    merged = Settings(**{**original.model_dump(), **kwargs})
    monkeypatch.setattr(config, "get_settings", lambda: merged)
    return merged


# ── public endpoints ────────────────────────────────────────────────────────


class TestPublicEndpoints:
    def test_health_public(self, client):
        assert client.get("/api/health").status_code == 200

    def test_config_payload(self, client):
        r = client.get("/api/config")
        assert r.status_code == 200
        body = r.json()
        assert "app" in body
        assert "version" in body
        assert body["autotype_mode"] in ("local", "agent")
        assert "agent_url" in body
        assert "auth_required" in body

    def test_config_still_public_when_auth_enabled(self, client, monkeypatch):
        _patch_settings(monkeypatch, auth_required=True, api_key="sekrit")
        assert client.get("/api/config").status_code == 200
        assert client.get("/api/health").status_code == 200


# ── API-key authentication ──────────────────────────────────────────────────


class TestApiKeyAuth:
    def test_auth_off_by_default(self, client):
        # With auth disabled (default), /api/* works with no key at all.
        r = client.post("/api/chat/check", json={"reply": "hi", "recent_replies": []})
        assert r.status_code == 200

    def test_401_without_key(self, client, monkeypatch):
        _patch_settings(monkeypatch, auth_required=True, api_key="sekrit")
        r = client.post("/api/chat/check", json={"reply": "hi", "recent_replies": []})
        assert r.status_code == 401
        assert "API key" in r.json()["detail"]

    def test_401_with_wrong_key(self, client, monkeypatch):
        _patch_settings(monkeypatch, auth_required=True, api_key="sekrit")
        r = client.post(
            "/api/chat/check",
            json={"reply": "hi", "recent_replies": []},
            headers={"X-API-Key": "wrong"},
        )
        assert r.status_code == 401

    def test_200_with_x_api_key(self, client, monkeypatch):
        _patch_settings(monkeypatch, auth_required=True, api_key="sekrit")
        r = client.post(
            "/api/chat/check",
            json={"reply": "hi", "recent_replies": []},
            headers={"X-API-Key": "sekrit"},
        )
        assert r.status_code == 200

    def test_200_with_bearer(self, client, monkeypatch):
        _patch_settings(monkeypatch, auth_required=True, api_key="sekrit")
        r = client.post(
            "/api/chat/check",
            json={"reply": "hi", "recent_replies": []},
            headers={"Authorization": "Bearer sekrit"},
        )
        assert r.status_code == 200

    def test_auth_applies_to_write_endpoints_too(self, client, monkeypatch):
        _patch_settings(monkeypatch, auth_required=True, api_key="sekrit")
        r = client.post(
            "/api/conversations",
            json={"title": "T", "messages": "hi", "suggestions": []},
            headers={"X-API-Key": "nope"},
        )
        assert r.status_code == 401


# ── rate limiting ───────────────────────────────────────────────────────────


class TestRateLimit:
    def test_limit_exceeded_returns_429(self, client, monkeypatch):
        _patch_settings(monkeypatch, rate_limit_requests=2, rate_limit_window_seconds=60)
        body = {"reply": "hi", "recent_replies": []}
        assert client.post("/api/chat/check", json=body).status_code == 200
        assert client.post("/api/chat/check", json=body).status_code == 200
        third = client.post("/api/chat/check", json=body)
        assert third.status_code == 429
        assert "Rate limit" in third.json()["detail"]
        assert "Retry-After" in third.headers

    def test_resets_after_window(self, client, monkeypatch):
        _patch_settings(monkeypatch, rate_limit_requests=1, rate_limit_window_seconds=1)
        body = {"reply": "hi", "recent_replies": []}
        assert client.post("/api/chat/check", json=body).status_code == 200
        assert client.post("/api/chat/check", json=body).status_code == 429
        import time

        time.sleep(1.1)
        assert client.post("/api/chat/check", json=body).status_code == 200

    def test_public_endpoints_not_throttled(self, client, monkeypatch):
        _patch_settings(monkeypatch, rate_limit_requests=1, rate_limit_window_seconds=60)
        assert client.get("/api/config").status_code == 200
        assert client.get("/api/config").status_code == 200


# ── AUTOTYPE_MODE=agent forwarding ──────────────────────────────────────────


class TestAgentForwarding:
    def _enable_autotype(self, client):
        client.put("/api/settings", json={"autotype_enabled": True})

    def _fake_httpx(self, monkeypatch, agent_response, status_code=200):
        import backend.routes.autotype as autotype_mod

        resp = MagicMock()
        resp.status_code = status_code
        resp.json.return_value = agent_response

        def raise_for_status():
            if status_code >= 400:
                raise RuntimeError("upstream error")
        resp.raise_for_status.side_effect = raise_for_status

        fake = MagicMock()
        fake.post.return_value = resp
        fake.get.return_value = resp
        monkeypatch.setattr(autotype_mod, "httpx", fake)
        return fake

    def test_requires_agent_url_in_agent_mode(self, client, monkeypatch):
        _patch_settings(monkeypatch, autotype_mode="agent", agent_callback_url="")
        self._enable_autotype(client)
        r = client.post(
            "/api/autotype/type",
            json={"text": "Thanks for the update!", "countdown_seconds": 0, "interval": 0, "approved": False},
        )
        assert r.status_code == 503
        assert "AGENT_CALLBACK_URL" in r.json()["detail"]

    def test_forwards_type_to_agent(self, client, monkeypatch):
        _patch_settings(
            monkeypatch,
            autotype_mode="agent",
            agent_callback_url="http://127.0.0.1:8799",
        )
        self._enable_autotype(client)
        fake = self._fake_httpx(
            monkeypatch,
            {"completed": True, "cancelled": False, "chars_typed": 8, "message": "typed"},
        )
        r = client.post(
            "/api/autotype/type",
            json={"text": "Thanks!", "countdown_seconds": 0, "interval": 0, "approved": False},
        )
        assert r.status_code == 200
        assert r.json()["completed"] is True
        fake.post.assert_called_once()
        call = fake.post.call_args
        assert "/type" in call.args[0]
        assert call.kwargs["json"]["text"] == "Thanks!"
        assert call.kwargs["json"]["approved"] is False

    def test_gate_still_blocks_before_forwarding(self, client, monkeypatch):
        _patch_settings(
            monkeypatch,
            autotype_mode="agent",
            agent_callback_url="http://127.0.0.1:8799",
        )
        self._enable_autotype(client)
        self._fake_httpx(monkeypatch, {})
        # BLOCK content must never be forwarded to the agent.
        r = client.post(
            "/api/autotype/type",
            json={"text": "Send me a nude photo.", "countdown_seconds": 0, "interval": 0, "approved": True},
        )
        assert r.status_code == 403

    def test_warn_requires_approval_before_forwarding(self, client, monkeypatch):
        _patch_settings(
            monkeypatch,
            autotype_mode="agent",
            agent_callback_url="http://127.0.0.1:8799",
        )
        self._enable_autotype(client)
        self._fake_httpx(monkeypatch, {})
        r = client.post(
            "/api/autotype/type",
            json={"text": "Do you want to have sex tonight?", "countdown_seconds": 0, "interval": 0, "approved": False},
        )
        assert r.status_code == 403

    def test_status_forwarded_to_agent(self, client, monkeypatch):
        _patch_settings(
            monkeypatch,
            autotype_mode="agent",
            agent_callback_url="http://127.0.0.1:8799",
        )
        fake = self._fake_httpx(monkeypatch, {"active": False, "message": "idle."})
        r = client.get("/api/autotype/status")
        assert r.status_code == 200
        assert r.json()["active"] is False
        fake.get.assert_called_once()
        assert "/status" in fake.get.call_args.args[0]

    def test_unreachable_agent_returns_502(self, client, monkeypatch):
        _patch_settings(
            monkeypatch,
            autotype_mode="agent",
            agent_callback_url="http://127.0.0.1:8799",
        )
        self._enable_autotype(client)
        import backend.routes.autotype as autotype_mod

        def boom(*a, **kw):
            raise ConnectionError("refused")

        fake = MagicMock()
        fake.post.side_effect = boom
        fake.get.side_effect = boom
        monkeypatch.setattr(autotype_mod, "httpx", fake)
        r = client.post(
            "/api/autotype/type",
            json={"text": "Thanks!", "countdown_seconds": 0, "interval": 0, "approved": False},
        )
        assert r.status_code == 502

    def test_default_mode_still_runs_local(self, client, monkeypatch):
        """With autotype_mode=local (default) everything works exactly as before."""
        from backend.services import autotype_service

        fake = MagicMock()
        monkeypatch.setattr(autotype_service, "pyautogui", fake)
        monkeypatch.setattr(autotype_service, "_user32", None)
        self._enable_autotype(client)
        r = client.post(
            "/api/autotype/type",
            json={"text": "abc", "countdown_seconds": 0, "interval": 0, "approved": False},
        )
        assert r.status_code == 200
        assert r.json()["completed"] is True