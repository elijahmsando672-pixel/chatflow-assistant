"""MessageMate local autotype agent (Runs on the operator's Windows PC).

This process NEVER talks to the OS browser/app logic except to type into
whatever text field currently has focus. It is the only component allowed to
own PyAutoGUI, the ESC emergency stop, and run the countdown.

Security model
--------------
The cloud API runs no PyAutoGUI. The cloud /api/autotype/* routes forward here
(see backend/routes/autotype.py). Before typing a single character, THIS agent
re-verifies the text against the cloud moderation endpoint. If the cloud is
unreachable, verification fails closed and nothing is typed.

Configuration (environment variables, or a local .env file):
  CHATFLOW_API_URL   required  e.g. https://your-app.onrender.com  (or http://127.0.0.1:8000 in dev)
  CHATFLOW_API_KEY   optional  the X-API-Key for the cloud backend
  AGENT_HOST         default 127.0.0.1  (stay on loopback!)
  AGENT_PORT         default 8799
  AGENT_API_KEY      optional  extra local token the dashboard must send as X-API-Key

Run:  python local_agent/app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx  # noqa: E402
from fastapi import FastAPI, HTTPException, Header, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from backend.services.autotype_service import shared_coordinator  # noqa: E402

AGENT_HOST = os.getenv("AGENT_HOST", "127.0.0.1")
AGENT_PORT = int(os.getenv("AGENT_PORT", "8799"))
CLOUD_API_URL = (os.getenv("CHATFLOW_API_URL", "") or "").rstrip("/")
CLOUD_API_KEY = os.getenv("CHATFLOW_API_KEY", "")
AGENT_API_KEY = os.getenv("AGENT_API_KEY", "")
AGENT_CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("AGENT_CORS_ORIGINS", "*").split(",")
    if o.strip()
]

BLOCKED_MESSAGE = "MessageMate detected potentially unsafe content. Review the conversation manually before responding."
REVIEW_REQUIRED_MESSAGE = (
    "This message is flagged for safety review. Approve it explicitly in the "
    "dashboard before typing it into the chat."
)

app = FastAPI(title="MessageMate Local Agent", version="0.1.0")

# The cloud-hosted dashboard calls this local loopback agent from the browser.
# CORS must allow that origin; default is permissive for local-only use.
app.add_middleware(
    CORSMiddleware,
    allow_origins=AGENT_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TypeRequest(BaseModel):
    text: str = Field(..., max_length=12000)
    countdown_seconds: int = 0
    interval: float = 0.01
    approved: bool = False


def _require_local_key(x_api_key: str | None) -> None:
    """Optional loopback authentication between the dashboard and the agent."""
    if AGENT_API_KEY and not (x_api_key and _safe_eq(x_api_key, AGENT_API_KEY)):
        raise HTTPException(status_code=401, detail="Invalid or missing agent API key.")


def _safe_eq(a: str, b: str) -> bool:
    import secrets

    return secrets.compare_digest(a.encode(), b.encode())


def _cloud_moderation(text: str) -> dict:
    """Re-verify content against the cloud backend. Fails closed on errors."""
    if not CLOUD_API_URL:
        raise HTTPException(
            status_code=503,
            detail="Local agent misconfigured: CHATFLOW_API_URL is not set.",
        )
    try:
        resp = httpx.post(
            f"{CLOUD_API_URL}/api/chat/check",
            json={"reply": text, "recent_replies": []},
            headers={"X-API-Key": CLOUD_API_KEY},
            timeout=30.0,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        # Fail closed: do NOT type if we cannot confirm the content is safe.
        raise HTTPException(
            status_code=502,
            detail="Could not reach the MessageMate cloud API for safety verification. Nothing was typed.",
        ) from exc

    moderation = resp.json().get("moderation", {})
    if not moderation:
        raise HTTPException(status_code=502, detail="Cloud moderation response was empty. Nothing was typed.")
    return moderation


def _gate(payload: TypeRequest) -> None:
    """Moderation gate identical in spirit to the cloud gate (defense in depth)."""
    moderation = _cloud_moderation(payload.text)
    action = moderation.get("action", "HUMAN_REVIEW")
    if action == "BLOCK":
        raise HTTPException(status_code=403, detail=BLOCKED_MESSAGE)
    if action in ("WARN", "HUMAN_REVIEW") and not payload.approved:
        raise HTTPException(status_code=403, detail=REVIEW_REQUIRED_MESSAGE)


def _run(payload: TypeRequest) -> dict:
    result = shared_coordinator.run(
        text=payload.text,
        countdown_seconds=payload.countdown_seconds,
        interval=payload.interval,
    )
    return result.to_dict()


@app.post("/type")
def agent_type(payload: TypeRequest, x_api_key: str | None = Header(default=None)):
    _require_local_key(x_api_key)
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Nothing to type.")
    _gate(payload)
    return _run(TypeRequest(**{**payload.model_dump(), "countdown_seconds": 0}))


@app.post("/start")
def agent_start(payload: TypeRequest, x_api_key: str | None = Header(default=None)):
    _require_local_key(x_api_key)
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Nothing to type.")
    _gate(payload)
    return _run(payload)


@app.post("/cancel")
def agent_cancel(x_api_key: str | None = Header(default=None)):
    _require_local_key(x_api_key)
    shared_coordinator.controller.cancel()
    return {"cancelled": True, "message": "Typing cancelled."}


@app.get("/status")
def agent_status(x_api_key: str | None = Header(default=None)):
    _require_local_key(x_api_key)
    return {
        "active": shared_coordinator.controller.is_active,
        "message": "Autotype is " + ("running." if shared_coordinator.controller.is_active else "idle."),
    }


@app.get("/")
def agent_home():
    return {
        "app": "MessageMate Local Agent",
        "ok": True,
        "cloud_api": CLOUD_API_URL or "(not configured)",
        "tip": "Open the cloud dashboard, generate a reply, approve it, then press 'Type into chat'.",
    }


if __name__ == "__main__":
    import uvicorn

    if not CLOUD_API_URL:
        print("WARNING: CHATFLOW_API_URL is not set; the agent will refuse every type request.")
    print(f"\n  MessageMate local autotype agent")
    print(f"  Listening on http://{AGENT_HOST}:{AGENT_PORT} (loopback only)")
    print(f"  Verifies content with cloud backend at: {CLOUD_API_URL or '(not configured)'}\n")
    uvicorn.run(app, host=AGENT_HOST, port=AGENT_PORT)