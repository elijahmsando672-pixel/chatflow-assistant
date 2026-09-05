"""Autotype endpoints - keyboard-assistance ONLY.

These endpoints type text into the currently focused window. They never press
Enter, never click anything, never submit forms and never interact with any
specific service. Autotype must be explicitly enabled in settings.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.settings import Settings as SettingsModel
from backend.routes.settings import _ensure_row
from backend.schemas.settings import AutotypeStart
from backend.services.autotype_service import shared_coordinator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/autotype", tags=["autotype"])


@router.post("/start")
def start_autotype(payload: AutotypeStart, db: Session = Depends(get_db)):
    """Full coordinated flow: countdown, then type. Blocks until done/cancelled."""
    _require_enabled(db)
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Nothing to type.")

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
    shared_coordinator.controller.cancel()
    return {"cancelled": True, "message": "Typing cancelled."}


@router.get("/status")
def autotype_status():
    return {
        "active": shared_coordinator.controller.is_active,
        "message": "Autotype is " + ("running." if shared_coordinator.controller.is_active else "idle."),
    }