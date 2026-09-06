"""Settings endpoints. Autotype must be explicitly enabled by the user."""
import logging

from fastapi import APIRouter, Depends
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


def _settings_out(row: SettingsModel) -> SettingsOut:
    return SettingsOut(
        default_tone=row.default_tone,
        ai_model=row.ai_model,
        temperature=row.temperature,
        default_response_length=row.default_response_length,
        preferred_style=row.preferred_style,
        emoji_preference=row.emoji_preference,
        active_profile_id=row.active_profile_id,
        typing_interval=row.typing_interval,
        countdown_seconds=row.countdown_seconds,
        autotype_enabled=row.autotype_enabled,
        theme=row.theme,
    )


@router.get("", response_model=SettingsOut)
def get_settings(db: Session = Depends(get_db)):
    row = _ensure_row(db)
    return _settings_out(row)


@router.put("", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    row = _ensure_row(db)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if hasattr(row, key) and value is not None:
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    logger.info("Settings updated")
    return _settings_out(row)