"""Autotype endpoints - keyboard-assistance ONLY.

These endpoints type text into the currently focused window. They never press
Enter, never click anything, never submit forms and never interact with any
specific service. Autotype must be explicitly enabled in settings.

Deployment topology
-------------------
* autotype_mode="local" (default): PyAutoGUI runs in this process (local dev).
* autotype_mode="agent": the cloud API NEVER runs PyAutoGUI. A Final safety
  gate runs here, then the request is forwarded to the local Windows agent
  (agent_callback_url), which performs the countdown and types into the
  operator's focused field. ESC emergency stop stays on the local machine.

In both modes a moderation gate runs immediately before anything is typed:
- BLOCK         -> typing is refused outright.
- WARN/HUMAN    -> typing is refused unless the text was explicitly approved
                   by the human operator.
- ALLOW         -> the pipeline continues normally.
"""
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend import config
from backend.database import get_db
from backend.models.settings import Settings as SettingsModel
from backend.routes.settings import _ensure_row
from backend.schemas.settings import AutotypeStart
from backend.services.autotype_service import shared_coordinator
from backend.services.moderation import classify

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/autotype", tags=["autotype"])

BLOCKED_MESSAGE = "MessageMate detected potentially unsafe content. Review the conversation manually before responding."
REVIEW_REQUIRED_MESSAGE = (
    "This message is flagged for safety review. Approve it explicitly in the "
    "dashboard before typing it into the chat."
)

_AGENT_TIMEOUT = 300.0  # typing must remain cancellable for a long callback


def _agent_request(path: str, payload: dict | None = None):
    """Forward a request to the local Windows autotype agent (agent mode)."""
    settings = config.get_settings()
    base = (settings.agent_callback_url or "").rstrip("/")
    if not base:
        raise HTTPException(
            status_code=503,
            detail="Agent mode requires AGENT_CALLBACK_URL pointing at the local autotype agent.",
        )
    try:
        if payload is None:
            resp = httpx.get(f"{base}{path}", timeout=_AGENT_TIMEOUT)
        else:
            resp = httpx.post(f"{base}{path}", json=payload, timeout=_AGENT_TIMEOUT)
        resp.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - shim failure -> clean 502 for the operator
        logger.warning("Autotype agent unreachable at %s: %s", base, exc)
        raise HTTPException(
            status_code=502,
            detail="The local autotype agent is unreachable. Is it running?",
        ) from exc
    return resp.json()


def _moderation_gate(text: str, approved: bool) -> None:
    """Final safety check immediately before the autotype helper runs.

    Raises HTTPException with a safe, user-facing message when the text may not
    be typed. The classifier fails closed, so an unclassifiable message becomes
    HUMAN_REVIEW and still requires explicit approval.
    """
    verdict = classify(text)
    if verdict.action == "BLOCK":
        logger.info(
            "Autotype refused (category=%s, action=%s)",
            verdict.category,
            verdict.action,
        )
        raise HTTPException(status_code=403, detail=BLOCKED_MESSAGE)
    if verdict.action in ("WARN", "HUMAN_REVIEW") and not approved:
        logger.info(
            "Autotype requires explicit approval (category=%s, action=%s)",
            verdict.category,
            verdict.action,
        )
        raise HTTPException(status_code=403, detail=REVIEW_REQUIRED_MESSAGE)


@router.post("/start")
def start_autotype(payload: AutotypeStart, db: Session = Depends(get_db)):
    """Full coordinated flow: countdown, then type. Blocks until done/cancelled."""
    _require_enabled(db)
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Nothing to type.")
    _moderation_gate(payload.text, payload.approved)

    if config.get_settings().autotype_mode == "agent":
        return _agent_request("/start", payload.model_dump())

    result = shared_coordinator.run(
        text=payload.text,
        countdown_seconds=int(payload.countdown_seconds),
        interval=float(payload.interval),
    )
    return result.to_dict()


@router.post("/type")
def type_autotype(payload: AutotypeStart, db: Session = Depends(get_db)):
    """Type text into the currently focused field immediately (no countdown).

    Used by the frontend after it has run the visible countdown itself.
    Still fully cancellable via the /cancel endpoint and the ESC key.
    """
    _require_enabled(db)
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Nothing to type.")
    _moderation_gate(payload.text, payload.approved)

    if config.get_settings().autotype_mode == "agent":
        return _agent_request("/type", payload.model_dump())

    countdown = int(payload.countdown_seconds)
    interval = float(payload.interval)
    # countdown handled client-side; type immediately but keep interval.
    result = shared_coordinator.run(
        text=payload.text,
        countdown_seconds=0,
        interval=interval,
    )
    return result.to_dict()


def _require_enabled(db: Session) -> None:
    from backend.routes.settings import _ensure_row

    row: SettingsModel = _ensure_row(db)
    if not row.autotype_enabled:
        raise HTTPException(
            status_code=403,
            detail="Autotype is disabled. Enable it explicitly in Settings first.",
        )


@router.post("/cancel")
def cancel_autotype():
    if config.get_settings().autotype_mode == "agent":
        return _agent_request("/cancel")
    shared_coordinator.controller.cancel()
    return {"cancelled": True, "message": "Typing cancelled."}


@router.get("/status")
def autotype_status():
    if config.get_settings().autotype_mode == "agent":
        return _agent_request("/status")
    return {
        "active": shared_coordinator.controller.is_active,
        "message": "Autotype is " + ("running." if shared_coordinator.controller.is_active else "idle."),
    }