"""Writing Profile endpoints - generic custom freelancer writing profiles.

Profiles are stored locally and contain no credentials, tokens, cookies or
platform account data. Activating a profile deactivates the previous one.
Only one profile can be active at a time.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.writing_profile import WritingProfile
from backend.schemas.writing_profile import (
    WritingProfileCreate,
    WritingProfileListItem,
    WritingProfileOut,
    WritingProfileUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def default_profile_data() -> dict:
    """Return a sensible, generic default writing profile.

    This replaces the old hardcoded Cloudworker profile. It is intentionally
    platform-agnostic - the user is expected to edit it for their own context.
    """
    return {
        "name": "Custom Freelancer Writing Profile",
        "role": "Freelance customer support specialist",
        "description": (
            "A general-purpose writing profile for freelance customer support. "
            "Edit this to match your own role, experience and business."
        ),
        "communication_style": "friendly",
        "preferred_tone": "Friendly",
        "topics_can_discuss": "",
        "topics_to_avoid": "",
        "custom_instructions": (
            "- Keep replies polite, professional and friendly.\n"
            "- Acknowledge the customer's message and show you understand their situation.\n"
            "- Provide clear, concrete next steps or solutions where relevant.\n"
            "- Do not invent facts about yourself, the company, pricing, or delivery "
            "times unless they are present in the conversation context.\n"
            "- If the customer is upset, be empathetic first, then offer a solution.\n"
            "- Keep replies concise; avoid fluff and corporate jargon.\n"
            "- Never use pressure tactics or deception.\n"
            "- If information is missing, it is acceptable to ask a clarifying "
            "question rather than guess.\n"
            "- NEVER request passwords, PINs, card numbers, CVVs, or one-time "
            "verification codes from customers.\n"
            "- NEVER claim to have performed an action you did not actually perform."
        ),
        "example_replies": "",
        "greeting_preference": "",
        "closing_preference": "",
        "min_reply_length": 10,
        "max_reply_length": 500,
        "is_active": True,
    }


@router.get("", response_model=list[WritingProfileListItem])
def list_profiles(db: Session = Depends(get_db)):
    items = db.query(WritingProfile).order_by(WritingProfile.is_active.desc(), WritingProfile.created_at.desc()).all()
    return [
        WritingProfileListItem(
            id=p.id,
            name=p.name,
            role=p.role,
            is_active=p.is_active,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
        for p in items
    ]


@router.get("/active", response_model=WritingProfileOut)
def get_active_profile(db: Session = Depends(get_db)):
    profile = db.query(WritingProfile).filter(WritingProfile.is_active.is_(True)).order_by(WritingProfile.id).first()
    if not profile:
        profile = _ensure_default_profile(db)
    return profile


@router.get("/{profile_id}", response_model=WritingProfileOut)
def get_profile(profile_id: int, db: Session = Depends(get_db)):
    profile = db.get(WritingProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return profile


@router.post("", response_model=WritingProfileOut, status_code=201)
def create_profile(payload: WritingProfileCreate, db: Session = Depends(get_db)):
    if db.query(WritingProfile).filter(WritingProfile.name == payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="A profile with this name already exists.")

    has_active = db.query(WritingProfile).filter(WritingProfile.is_active.is_(True)).first() is not None
    profile = WritingProfile(
        name=payload.name.strip(),
        role=payload.role.strip(),
        description=payload.description,
        communication_style=payload.communication_style,
        preferred_tone=payload.preferred_tone,
        topics_can_discuss=payload.topics_can_discuss,
        topics_to_avoid=payload.topics_to_avoid,
        custom_instructions=payload.custom_instructions,
        example_replies=payload.example_replies,
        greeting_preference=payload.greeting_preference,
        closing_preference=payload.closing_preference,
        min_reply_length=payload.min_reply_length,
        max_reply_length=payload.max_reply_length,
        is_active=not has_active,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    logger.info("Writing profile created: %r", profile.name)
    return profile


@router.put("/{profile_id}", response_model=WritingProfileOut)
def update_profile(profile_id: int, payload: WritingProfileUpdate, db: Session = Depends(get_db)):
    profile = db.get(WritingProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is None:
            continue
        if key == "name" and str(value).strip():
            value = str(value).strip()
            duplicate = db.query(WritingProfile).filter(WritingProfile.name == value, WritingProfile.id != profile_id).first()
            if duplicate:
                raise HTTPException(status_code=400, detail="A profile with this name already exists.")
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    logger.info("Writing profile updated: %r", profile.name)
    return profile


@router.delete("/{profile_id}", status_code=204)
def delete_profile(profile_id: int, db: Session = Depends(get_db)):
    profile = db.get(WritingProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    was_active = profile.is_active
    db.delete(profile)
    db.commit()
    # If the deleted profile was active, promote the next available one.
    if was_active:
        fallback = db.query(WritingProfile).order_by(WritingProfile.created_at.desc()).first()
        if fallback:
            fallback.is_active = True
            db.commit()
    logger.info("Writing profile deleted: id=%s", profile_id)


@router.post("/{profile_id}/duplicate", response_model=WritingProfileOut, status_code=201)
def duplicate_profile(profile_id: int, db: Session = Depends(get_db)):
    profile = db.get(WritingProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    base_name = profile.name.strip() or "Profile"
    new_name = f"{base_name} (Copy)"
    counter = 2
    while db.query(WritingProfile).filter(WritingProfile.name == new_name).first():
        new_name = f"{base_name} (Copy {counter})"
        counter += 1

    clone = WritingProfile(
        name=new_name,
        role=profile.role,
        description=profile.description,
        communication_style=profile.communication_style,
        preferred_tone=profile.preferred_tone,
        topics_can_discuss=profile.topics_can_discuss,
        topics_to_avoid=profile.topics_to_avoid,
        custom_instructions=profile.custom_instructions,
        example_replies=profile.example_replies,
        greeting_preference=profile.greeting_preference,
        closing_preference=profile.closing_preference,
        min_reply_length=profile.min_reply_length,
        max_reply_length=profile.max_reply_length,
        is_active=False,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    logger.info("Writing profile duplicated: %r -> %r", profile.name, clone.name)
    return clone


@router.post("/{profile_id}/activate", response_model=WritingProfileOut)
def activate_profile(profile_id: int, db: Session = Depends(get_db)):
    profile = db.get(WritingProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    if profile.is_active:
        return profile

    db.query(WritingProfile).update({WritingProfile.is_active: False})
    profile.is_active = True
    db.commit()
    db.refresh(profile)
    logger.info("Writing profile activated: %r", profile.name)
    return profile


@router.post("/{profile_id}/reset", response_model=WritingProfileOut)
def reset_profile(profile_id: int, db: Session = Depends(get_db)):
    """Reset a profile to the generic default content (keeps the original id)."""
    profile = db.get(WritingProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    defaults = default_profile_data()
    profile.name = (profile.name or "Custom Freelancer Writing Profile").strip() or "Custom Freelancer Writing Profile"
    profile.role = defaults["role"]
    profile.description = defaults["description"]
    profile.communication_style = defaults["communication_style"]
    profile.preferred_tone = defaults["preferred_tone"]
    profile.topics_can_discuss = defaults["topics_can_discuss"]
    profile.topics_to_avoid = defaults["topics_to_avoid"]
    profile.custom_instructions = defaults["custom_instructions"]
    profile.example_replies = defaults["example_replies"]
    profile.greeting_preference = defaults["greeting_preference"]
    profile.closing_preference = defaults["closing_preference"]
    profile.min_reply_length = defaults["min_reply_length"]
    profile.max_reply_length = defaults["max_reply_length"]
    db.commit()
    db.refresh(profile)
    logger.info("Writing profile reset: %r", profile.name)
    return profile


def _ensure_default_profile(db: Session) -> WritingProfile:
    """Create the default profile if none exist. Only one is created on first use."""
    profile = db.query(WritingProfile).order_by(WritingProfile.id).first()
    if profile is None:
        defaults = default_profile_data()
        profile = WritingProfile(**defaults)
        db.add(profile)
        db.commit()
        db.refresh(profile)
        logger.info("Default writing profile created: %r", profile.name)
    return profile