"""Settings endpoints. Autotype must be explicitly enabled by the user."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.settings import Settings as SettingsModel
from backend.schemas.settings import SettingsOut, SettingsUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _ensure_row(db: Session) -> SettingsModel:
    row = db.query(SettingsModel).first()
    if row is None:
        row = SettingsModel()
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("", response_model=SettingsOut)
def get_settings(db: Session = Depends(get_db)):
    row = _ensure_row(db)
    return SettingsOut(
        default_tone=row.default_tone,
        typing_interval=row.typing_interval,
        countdown_seconds=row.countdown_seconds,
        autotype_enabled=row.autotype_enabled,
        theme=row.theme,
        ai_model=row.ai_model,
    )


@router.put("", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    row = _ensure_row(db)
    row.default_tone = payload.default_tone
    row.typing_interval = payload.typing_interval
    row.countdown_seconds = payload.countdown_seconds
    row.autotype_enabled = payload.autotype_enabled
    row.theme = payload.theme
    row.ai_model = payload.ai_model
    db.commit()
    db.refresh(row)
    return SettingsOut(
        default_tone=row.default_tone,
        typing_interval=row.typing_interval,
        countdown_seconds=row.countdown_seconds,
        autotype_enabled=row.autotype_enabled,
        theme=row.theme,
        ai_model=row.ai_model,
    )