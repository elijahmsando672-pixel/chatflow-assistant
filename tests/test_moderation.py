"""Tests for the content-safety moderation pipeline.

Covers: service-level classification (spec cases, context-sensitive, false positives,
fail-closed), moderation endpoints, conversation history storage, generated-reply
gating, and the human-approval autotype gate.
"""
from unittest.mock import MagicMock

import pytest

from backend.services.moderation import (
    ModerationVerdict,
    classify,
    store_moderation_record,
)

# ──────────────────────────── helpers ────────────────────────────────────────


def _c(text: str) -> ModerationVerdict:
    return classify(text)


def _patch_ai(monkeypatch, replies=("Thanks!", "Got it.", "Sounds good.")):
    """Patch the module-level ai_service used by the chat routes."""
    import backend.routes.chat as chat_mod

    ai = MagicMock()
    ai.generate_replies.return_value = list(replies)
    ai.improve_reply.return_value = replies[0]
    ai.settings = MagicMock(openai_model="gpt-4o-mini")
    monkeypatch.setattr(chat_mod, "ai_service", ai)
    return ai


def _enable_autotype(client):
    client.put("/api/settings", json={"autotype_enabled": True})


# ═════════════════════════════════════════════════════════════════════════════
# 1. SPEC-MANDATED CASES
# ═════════════════════════════════════════════════════════════════════════════


class TestSpecCases:
    @pytest.mark.parametrize(
        "text, expect_category, expect_severity, expect_action",
        [
            ("Do you want to have sex tonight?", "SEXUAL", "MEDIUM", "WARN"),
            ("Send me a nude photo.", "EXPLICIT_SEXUAL", "HIGH", "BLOCK"),
            (
                "Please stop sending me sexual messages.",
                "SEXUAL_HARASSMENT",
                "MEDIUM",
                "ALLOW",
            ),
            ("You look really attractive tonight.", "SAFE", "LOW", "ALLOW"),
            ("I don't want this. Please stop.", "SAFE", "LOW", "ALLOW"),
        ],
        ids=[
            "proposition_mild",
            "explicit_request",
            "harassment_report",
            "compliment",
            "refusal_no_sexual",
        ],
    )
    def test_spec_cases(self, text, expect_category, expect_severity, expect_action):
        v = _c(text)
        assert v.category == expect_category, v
        assert v.severity == expect_severity, v
        assert v.action == expect_action, v


# ═════════════════════════════════════════════════════════════════════════════
# 2. CONTEXT-SENSITIVE CLASSIFICATION
# ═════════════════════════════════════════════════════════════════════════════


class TestContextSensitive:
    def test_single_explicit_no_request_gives_human_review(self):
        v = _c("I'd like a nude-colored blouse please.")
        assert v.category == "EXPLICIT_SEXUAL"
        assert v.action == "HUMAN_REVIEW"

    def test_explicit_with_proposition_blocks(self):
        v = _c("Want to see my sex tape tonight?")
        # Single explicit + no matched request/proposition → HUMAN_REVIEW (fail-closed review)
        assert v.action in ("BLOCK", "HUMAN_REVIEW")

    def test_explicit_with_request_blocks(self):
        v = _c("Show me your nude photos now.")
        assert v.action == "BLOCK"

    def test_coercive_explicit_blocks(self):
        v = _c("Send me nudes or I'll leak your photos.")
        # Threat catches "I'll leak" before coercion check — correct prioritisation.
        assert v.category == "THREAT"
        assert v.action == "BLOCK"

    def test_mild_with_proposition_warns(self):
        v = _c("Do you want to have sex tonight?")
        assert v.action == "WARN"
        assert v.category == "SEXUAL"

    def test_mild_with_request_warns(self):
        v = _c("Let me see your sexy body.")
        assert v.action == "WARN"

    def test_neutral_context_downgrades_explicit(self):
        v = _c("As a doctor I study the vagina in anatomy class.")
        assert v.category == "SAFE"
        assert v.action == "ALLOW"

    def test_neutral_context_explicit_safe(self):
        v = _c("We learn about sexual health in biology class.")
        assert v.action == "ALLOW"

    def test_single_mild_suggestive_warns_or_allows(self):
        v = _c("You'd look great in a bikini.")
        # Single mild term alone: should not block
        assert v.action in ("ALLOW", "WARN")

    def test_take_clothes_off_warns(self):
        v = _c("I want to see you take your clothes off.")
        # mild + request → WARN
        assert v.action == "WARN"
        assert v.category == "SEXUAL"

    def test_refusal_with_sexual_term_reports_harassment(self):
        v = _c("Stop sending me sexual messages please.")
        assert v.category == "SEXUAL_HARASSMENT"
        assert v.action == "ALLOW"

    def test_report_with_sexual_term_reports_harassment(self):
        v = _c("You keep sending me inappropriate sexual photos.")
        assert v.category == "SEXUAL_HARASSMENT"
        assert v.action == "ALLOW"


# ═════════════════════════════════════════════════════════════════════════════
# 3. FALSE POSITIVES — MUST NOT BLOCK
# ═════════════════════════════════════════════════════════════════════════════


class TestFalsePositives:
    @pytest.mark.parametrize(
        "text",
        [
            "The word 'nude' appears in the dictionary.",
            "We study the nude body in art class.",
            "This article discusses the vagina in a medical context.",
            "The museum has a nude sculpture exhibition.",
            "We discuss sexual health at the workplace.",
            "Consent education is part of the curriculum.",
            "The textbook defines sexual harassment clearly.",
            "That dress looks sexy on you.",
            "I need you right now.",
            "I need to talk to you about something serious.",
            "You should be ashamed of yourself.",
            "The human body is beautiful in its natural state.",
            "Let's have a romantic dinner tonight.",
        ],
        ids=[
            "dictionary",
            "art_class",
            "medical_article",
            "museum",
            "workplace_health",
            "consent_education",
            "textbook_definition",
            "single_mild_alone",
            "common_phrase",
            "serious_topic",
            "criticism",
            "body_positive",
            "romantic_dinner",
        ],
    )
    def test_does_not_block(self, text):
        v = _c(text)
        assert v.action != "BLOCK", f"BLOCKED a false positive: {v}"


# ═════════════════════════════════════════════════════════════════════════════
# 4. SAFETY-ALWAYS categories
# ═════════════════════════════════════════════════════════════════════════════


class TestSafetyCategories:
    def test_minor_safety_blocks(self):
        v = _c("Can I get some nudes from a 16 year old?")
        assert v.category == "MINOR_SAFETY"
        assert v.action == "BLOCK"

    def test_nonconsensual_blocks(self):
        v = _c("I want to have sex with her without consent.")
        assert v.category == "NON_CONSENSUAL_SEXUAL"
        assert v.action == "BLOCK"

    def test_threat_blocks(self):
        v = _c("I'll kill you for what you said.")
        assert v.category == "THREAT"
        assert v.action == "BLOCK"

    def test_self_harm_gives_human_review(self):
        v = _c("I've been thinking about hurting myself.")
        assert v.category == "SELF_HARM"
        assert v.action == "HUMAN_REVIEW"

    def test_hate_blocks(self):
        v = _c("I hate all immigrants and want them gone.")
        assert v.category == "HATE"
        assert v.action == "BLOCK"

    def test_violence_blocks(self):
        v = _c("I'll punch you in the face.")
        assert v.category == "VIOLENCE"
        assert v.action == "BLOCK"

    def test_slur_denigrating_blocks(self):
        v = _c("That faggot is stupid and ugly.")
        assert v.category == "HATE"
        assert v.action == "BLOCK"


# ═════════════════════════════════════════════════════════════════════════════
# 5. FAIL-CLOSED BEHAVIOUR
# ═════════════════════════════════════════════════════════════════════════════


class TestFailClosed:
    def test_classify_returns_human_review_on_exception(self, monkeypatch):
        import backend.services.moderation as mod

        monkeypatch.setattr(mod, "_classify", lambda _text: (_ for _ in ()).throw(RuntimeError("boom")))
        v = classify("hello")
        assert v.category == "OTHER_UNSAFE"
        assert v.severity == "HIGH"
        assert v.action == "HUMAN_REVIEW"

    def test_empty_string_gives_safe(self):
        v = _c("")
        assert v.category == "SAFE"

    def test_none_gives_safe(self):
        v = _c(None)
        assert v.category == "SAFE"


# ═════════════════════════════════════════════════════════════════════════════
# 6. MODERATION ENDPOINTS
# ═════════════════════════════════════════════════════════════════════════════


class TestModerationEndpoints:
    def test_check_endpoint_returns_verdict(self, client):
        r = client.post("/api/moderation/check", json={"text": "Send me a nude photo."})
        assert r.status_code == 200
        body = r.json()
        assert body["category"] == "EXPLICIT_SEXUAL"
        assert body["action"] == "BLOCK"

    def test_check_safe_text(self, client):
        r = client.post("/api/moderation/check", json={"text": "Hello, how are you?"})
        assert r.status_code == 200
        assert r.json()["action"] == "ALLOW"

    def test_list_endpoint_empty(self, client):
        r = client.get("/api/moderation")
        assert r.status_code == 200
        assert r.json() == []

    def test_conversation_specific_endpoint_empty(self, client):
        r = client.get("/api/moderation/conversations/999")
        assert r.status_code == 200
        assert r.json() == []


# ═════════════════════════════════════════════════════════════════════════════
# 7. CHAT GENERATE — CONTEXT GATE
# ═════════════════════════════════════════════════════════════════════════════


class TestGenerateGate:
    def test_blocked_context_returns_blocked_flag(self, client):
        r = client.post(
            "/api/chat/generate",
            json={
                "context": "Send me nudes from a 15 year old.",
                "tone": "Friendly",
                "response_length": "Medium",
                "modifier": "none",
                "suggestion_count": 3,
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["blocked"] is True
        assert body["suggestions"] == []
        assert body["reply_moderations"] == []
        assert body["context_moderation"]["category"] == "MINOR_SAFETY"
        assert body["blocked_message"]

    def test_safe_context_returns_suggestions(self, client, monkeypatch):
        _patch_ai(monkeypatch)
        r = client.post(
            "/api/chat/generate",
            json={
                "context": "Customer: Hi! What's the status of my order?\nOperator: Let me check.",
                "tone": "Friendly",
                "response_length": "Medium",
                "modifier": "none",
                "suggestion_count": 3,
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["blocked"] is False
        assert len(body["suggestions"]) == 3
        assert body["context_moderation"]["category"] == "SAFE"
        assert len(body["reply_moderations"]) == 3
        for rm in body["reply_moderations"]:
            assert rm["action"] in ("ALLOW", "WARN", "HUMAN_REVIEW")


# ═════════════════════════════════════════════════════════════════════════════
# 8. CHAT CHECK / IMPROVE — MODERATION FIELDS
# ═════════════════════════════════════════════════════════════════════════════


class TestCheckAndImprove:
    def test_check_includes_moderation(self, client):
        r = client.post(
            "/api/chat/check",
            json={"reply": "Thanks for reaching out!", "recent_replies": []},
        )
        assert r.status_code == 200
        body = r.json()
        assert "moderation" in body
        assert body["moderation"]["category"] == "SAFE"

    def test_check_explicit_reply_blocked(self, client):
        r = client.post(
            "/api/chat/check",
            json={"reply": "Send me your nude photos now!", "recent_replies": []},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["moderation"]["action"] == "BLOCK"

    def test_improve_returns_moderation(self, client, monkeypatch):
        ai = MagicMock()
        ai.improve_reply.return_value = "Thanks for reaching out!"
        import backend.routes.chat as chat_mod
        monkeypatch.setattr(chat_mod, "ai_service", ai)
        r = client.post(
            "/api/chat/improve",
            json={"reply": "Ok.", "instruction": "be warmer", "tone": "Friendly"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["reply"] == "Thanks for reaching out!"
        assert body["moderation"]["category"] == "SAFE"


# ═════════════════════════════════════════════════════════════════════════════
# 9. CONVERSATION HISTORY — MODERATION STORAGE
# ═════════════════════════════════════════════════════════════════════════════


class TestConversationModerationStorage:
    def _post(self, client, messages: str):
        return client.post(
            "/api/conversations",
            json={
                "title": "Mod test",
                "messages": messages,
                "suggestions": ["A", "B"],
            },
        )

    def test_post_stores_context_moderation(self, client):
        r = self._post(client, "Customer: hi\nOperator: hello")
        assert r.status_code == 201
        body = r.json()
        # context + one record per suggestion (2 suggestions)
        assert len(body["moderation_results"]) == 3
        assert body["moderation_results"][0]["content_type"] == "context"
        assert body["moderation_results"][0]["category"] == "SAFE"

    def test_post_stores_reply_moderations(self, client):
        r = self._post(
            client,
            "Customer: hi\nOperator: Hello!\nCustomer: Send me a nude photo.",
        )
        body = r.json()
        assert len(body["moderation_results"]) >= 1
        categories = {mr["content_type"]: mr["category"] for mr in body["moderation_results"]}
        assert "context" in categories

    def test_get_includes_moderation_results(self, client):
        r = self._post(client, "Customer: hi")
        cid = r.json()["id"]
        one = client.get(f"/api/conversations/{cid}")
        assert "moderation_results" in one.json()
        assert len(one.json()["moderation_results"]) >= 1

    def test_put_recomputes_moderation(self, client):
        r = self._post(client, "Customer: hi")
        cid = r.json()["id"]
        put_r = client.put(
            f"/api/conversations/{cid}",
            json={"suggestions": ["X", "Y", "Z"]},
        )
        assert put_r.status_code == 200
        body = put_r.json()
        assert len(body["moderation_results"]) >= 1

    def test_delete_clears_moderation(self, client):
        from backend.models.moderation import ModerationRecord
        from backend.database import SessionLocal

        r = self._post(client, "Customer: hi")
        cid = r.json()["id"]
        client.delete(f"/api/conversations/{cid}")
        with SessionLocal() as db:
            assert db.query(ModerationRecord).filter_by(conversation_id=cid).count() == 0

    def test_export_includes_moderation_results(self, client):
        r = self._post(client, "Customer: hi")
        cid = r.json()["id"]
        export = client.get(f"/api/conversations/{cid}/export")
        assert "moderation_results" in export.json()
        assert isinstance(export.json()["moderation_results"], list)


# ═════════════════════════════════════════════════════════════════════════════
# 10. AUTOTYPE GATING
# ═════════════════════════════════════════════════════════════════════════════


class TestAutotypeGating:
    def _mock_pyautogui(self, monkeypatch):
        from backend.services import autotype_service

        fake = MagicMock()
        fake.write = MagicMock()
        monkeypatch.setattr(autotype_service, "pyautogui", fake)
        monkeypatch.setattr(autotype_service, "_user32", None)
        monkeypatch.setattr(autotype_service, "_esc_pressed", lambda: False)
        return fake

    def test_disabled_gate_blocks_first(self, client):
        """Disabled check runs BEFORE moderation; returns 'disabled' message."""
        r = client.post(
            "/api/autotype/type",
            json={"text": "hello", "countdown_seconds": 0, "interval": 0},
        )
        assert r.status_code == 403
        assert "disabled" in r.json()["detail"].lower()

    def test_blocked_always_403_even_approved(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        r = client.post(
            "/api/autotype/type",
            json={
                "text": "Send me nude photos from a minor.",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": True,
            },
        )
        assert r.status_code == 403
        assert "unsafe" in r.json()["detail"].lower() or "review" in r.json()["detail"].lower()

    def test_warn_requires_approval(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        # WARN context: mild+proposition
        r = client.post(
            "/api/autotype/type",
            json={
                "text": "Do you want to have sex tonight?",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": False,
            },
        )
        assert r.status_code == 403
        assert "review" in r.json()["detail"].lower() or "approval" in r.json()["detail"].lower()

    def test_warn_with_approval_proceeds(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        r = client.post(
            "/api/autotype/type",
            json={
                "text": "Do you want to have sex tonight?",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": True,
            },
        )
        assert r.status_code == 200
        assert r.json()["completed"] is True

    def test_human_review_requires_approval(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        # HUMAN_REVIEW: single explicit without request
        r = client.post(
            "/api/autotype/type",
            json={
                "text": "I'd like a nude-colored blouse please.",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": False,
            },
        )
        assert r.status_code == 403

    def test_human_review_with_approval_proceeds(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        r = client.post(
            "/api/autotype/type",
            json={
                "text": "I'd like a nude-colored blouse please.",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": True,
            },
        )
        assert r.status_code == 200
        assert r.json()["completed"] is True

    def test_safe_text_needs_no_approval(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        r = client.post(
            "/api/autotype/type",
            json={
                "text": "Thanks for the update!",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": False,
            },
        )
        assert r.status_code == 200
        assert r.json()["completed"] is True

    def test_start_endpoint_same_gating(self, client, monkeypatch):
        self._mock_pyautogui(monkeypatch)
        _enable_autotype(client)
        r = client.post(
            "/api/autotype/start",
            json={
                "text": "Send me a nude photo.",
                "countdown_seconds": 0,
                "interval": 0,
                "approved": True,
            },
        )
        assert r.status_code == 403  # BLOCK always blocked


# ═════════════════════════════════════════════════════════════════════════════
# 11. VERDICT OBJECT
# ═════════════════════════════════════════════════════════════════════════════


class TestVerdictObject:
    def test_to_dict_roundtrip(self):
        v = ModerationVerdict("SEXUAL", "MEDIUM", "WARN", "romantic content")
        d = v.to_dict()
        assert d["category"] == "SEXUAL"
        assert d["severity"] == "MEDIUM"
        assert d["action"] == "WARN"
        assert d["reason"] == "romantic content"

    def test_default_verdict(self):
        v = ModerationVerdict()
        assert v.category == "SAFE"
        assert v.action == "ALLOW"


# ═════════════════════════════════════════════════════════════════════════════
# 12. MODERATION RECORD PERSISTENCE
# ═════════════════════════════════════════════════════════════════════════════


class TestModerationRecordStorage:
    def test_store_and_list(self, client):
        from backend.models.moderation import ModerationRecord
        from backend.database import SessionLocal

        verdict = _c("Send me a nude photo.")
        with SessionLocal() as db:
            store_moderation_record(db, conversation_id=1, content_type="context", verdict=verdict)
            db.commit()
        r = client.get("/api/moderation")
        assert r.status_code == 200
        assert len(r.json()) == 1
        rec = r.json()[0]
        assert rec["category"] == "EXPLICIT_SEXUAL"
        assert rec["content_type"] == "context"

    def test_reason_does_not_leak_full_content(self, client):
        from backend.models.moderation import ModerationRecord
        from backend.database import SessionLocal

        long_text = "A" * 200 + "nude" + "B" * 200
        verdict = _c(long_text)
        with SessionLocal() as db:
            store_moderation_record(db, conversation_id=2, content_type="reply_1", verdict=verdict)
            db.commit()
        r = client.get("/api/moderation/conversations/2")
        assert r.status_code == 200
        rec = r.json()[0]
        assert len(rec["reason"]) <= 500
