from fastapi import APIRouter, Depends

from backend.routes import chat, conversations, settings, autotype, knowledge_base, writing_profiles, moderation
from backend.security import check_rate_limit, require_api_key

# Public sub-paths (health/config) live outside this router. Every other /api/*
# endpoint is protected by the API key gate and rate limiter (both are no-ops
# when not enabled in settings, so local development is unaffected).
api_router = APIRouter(dependencies=[Depends(require_api_key), Depends(check_rate_limit)])
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(settings.router)
api_router.include_router(autotype.router)
api_router.include_router(knowledge_base.router)
api_router.include_router(writing_profiles.router)
api_router.include_router(moderation.router)

__all__ = ["api_router"]