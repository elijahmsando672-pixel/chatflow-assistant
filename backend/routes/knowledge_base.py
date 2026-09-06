"""Knowledge Base endpoints - store user-defined instructions/examples that
guide AI reply generation. Local storage only; never credentials.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.knowledge_base import KnowledgeBase
from backend.schemas.knowledge_base import KnowledgeBaseOut, KnowledgeBaseUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

# Default guidance tailored to a Cloudworker freelance support worker. This is
# editable by the operator; it is simply a helpful starting point.
_DEFAULT_INSTRUCTIONS = (
    "You are helping a freelance online support worker (Cloudworker) communicate with "
    "customers. The operator reviews and manually sends every message themselves; you "
    "never send anything.\n"
    "- Keep replies polite, professional and friendly.\n"
    "- Acknowledge the customer's message and show you understand their situation.\n"
    "- Provide clear, concrete next steps or solutions where relevant.\n"
    "- Do not invent facts about the operator, company policy, pricing, or delivery "
    "times unless they are present in the conversation context.\n"
    "- If the customer is upset, be empathetic first, then offer a solution.\n"
    "- Keep replies concise; avoid fluff and corporate jargon.\n"
    "- Never use pressure tactics or deception.\n"
    "- If information is missing, it is acceptable to ask a clarifying question rather "
    "than guess.\n"
    "- Order/shipping questions: politely confirm the order number first, then give a "
    "status update or offer to check/escalate.\n"
    "- Refunds and disputes: acknowledge frustration, explain the process in plain steps, "
    "and never promise specific amounts or timelines that are not in the context.\n"
    "- Product compatibility: ask for the exact model/version before confirming, and "
    "clearly separate what is confirmed from what still needs checking.\n"
    "- 'How do I ...' questions: give simple, numbered step-by-step instructions the "
    "customer can follow.\n"
    "- Escalations: for issues you cannot resolve, offer to escalate to a team lead or "
    "supervisor in a reassuring way.\n"
    "- NEVER request passwords, PINs, card numbers, CVVs, or one-time verification codes "
    "from customers. If credentials are involved, direct them to the provider's official "
    "support channel instead.\n"
    "- NEVER ask a customer to 'verify their account' by sharing sensitive data in the chat."
)

_DEFAULT_EXAMPLES = (
    "Customer: My order hasn't arrived yet and it's been two weeks.\n"
    "Good reply: I'm sorry your order still hasn't arrived — that's frustrating, and I "
    "understand why you'd want an update. Let me look into the delivery status for you. "
    "Could you confirm your order number so I can check on it right away?\n\n"
    "Customer: Here is my order number: 87213.\n"
    "Good reply: Thanks for confirming! From your order number, I can see your package "
    "is currently in transit and the carrier expects delivery within 2-3 business days. "
    "I'll keep watching it and let you know the moment it updates. Anything else I can "
    "help you with in the meantime?\n\n"
    "Customer: Can you tell me if this is compatible with my phone?\n"
    "Good reply: Great question! To give you the most accurate answer, could you let me "
    "know the exact phone model you're using? I'll confirm compatibility for you straight "
    "away.\n\n"
    "Customer: I want a refund. This is terrible.\n"
    "Good reply: I completely understand your frustration, and I apologize for the "
    "inconvenience. Let's get this sorted out. I'll walk you through the refund process "
    "now — can you confirm a few details so I can help?\n\n"
    "Customer: How do I reset my password?\n"
    "Good reply: Happy to help with that! Here's how to reset your password: 1) Go to the "
    "login page and click 'Forgot password'. 2) Enter the email associated with your "
    "account. 3) Open the reset link we send you and create a new password. If you don't "
    "see the email, check your spam folder — let me know and I can resend it.\n\n"
    "Customer: This keeps failing and I'm really frustrated. I want to speak to a manager.\n"
    "Good reply: I hear you, and I'm sorry this has been such a hassle. You deserve a "
    "straight answer, so I'm going to escalate this to my team lead right away. They'll "
    "review your case and get back to you with a resolution as soon as possible.\n\n"
    "Customer: 'Verify my account' they say — can you confirm my card number and password?\n"
    "Good reply: I'm glad you flagged this — please never share your card number or "
    "password in chat. For your safety, I'd recommend updating your password through the "
    "official account settings. Is there anything else I can help with today?"
)


def _ensure_singleton(db: Session) -> KnowledgeBase:
    """Return the single active knowledge base row, creating one if needed."""
    row = db.query(KnowledgeBase).order_by(KnowledgeBase.id).first()
    if row is None:
        row = KnowledgeBase(
            name="Cloudworker Freelancer",
            instructions=_DEFAULT_INSTRUCTIONS,
            examples=_DEFAULT_EXAMPLES,
            enabled=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("", response_model=KnowledgeBaseOut)
def get_knowledge_base(db: Session = Depends(get_db)):
    return _ensure_singleton(db)


@router.put("", response_model=KnowledgeBaseOut)
def update_knowledge_base(payload: KnowledgeBaseUpdate, db: Session = Depends(get_db)):
    row = _ensure_singleton(db)
    row.name = payload.name.strip() or "My Knowledge Base"
    row.instructions = payload.instructions
    row.examples = payload.examples
    row.enabled = payload.enabled
    db.commit()
    db.refresh(row)
    return row
