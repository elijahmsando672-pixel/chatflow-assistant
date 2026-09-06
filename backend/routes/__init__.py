from fastapi import APIRouter

from backend.routes import chat, conversations, settings, autotype, knowledge_base, writing_profiles

api_router = APIRouter()
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(settings.router)
api_router.include_router(autotype.router)
api_router.include_router(knowledge_base.router)
api_router.include_router(writing_profiles.router)

__all__ = ["api_router"]