from fastapi import APIRouter

from backend.routes import chat, conversations, settings, autotype

api_router = APIRouter()
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(settings.router)
api_router.include_router(autotype.router)

__all__ = ["api_router"]