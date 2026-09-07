"""Chatflow Assistant - FastAPI application entry point.

A human-in-the-loop AI reply assistant. The application NEVER sends messages
automatically. All AI output requires human review and manual sending.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import get_settings
from backend.database import Base, engine
from backend.routes import api_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

settings = get_settings()

# Import models so tables are registered before create_all.
from backend import models  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from backend.migrations import run_migrations
    run_migrations(engine)
    Base.metadata.create_all(bind=engine)
    logger.info("Database initialized")
    yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
app.include_router(api_router)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "dashboard.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "version": settings.version}


@app.get("/api/config")
def public_config() -> dict:
    """Public, unauthenticated client configuration.

    In agent mode the browser dashboard needs to know where the local autotype
    agent lives and how the backend is authenticated, without exposing secrets.
    """
    return {
        "app": settings.app_name,
        "version": settings.version,
        "auth_required": settings.auth_required,
        "autotype_mode": settings.autotype_mode,
        "agent_url": settings.agent_public_url,
        "api_base": settings.public_api_base,
        "health_check_path": "/api/health",
    }