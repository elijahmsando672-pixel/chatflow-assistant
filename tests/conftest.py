"""Pytest fixtures. Sets an isolated test database before the backend imports."""
import os
import tempfile
from pathlib import Path

# Must be set BEFORE any backend module import so the engine binds the test DB.
TEST_DB_PATH = Path(tempfile.gettempdir()) / "chatflow_test.db"
TEST_DB_PATH.unlink(missing_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["OPENAI_API_KEY"] = ""
os.environ["AUTOTYPE_ENABLED"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.config import get_settings  # noqa: E402

get_settings.cache_clear()

from backend.database import Base, SessionLocal, engine  # noqa: E402
import backend.models  # noqa: E402, F401  (register tables)
from backend.main import app  # noqa: E402

# Ensure tables exist before any test (including autouse fixtures) runs.
Base.metadata.create_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean_settings():
    """Reset all mutable tables to a clean state before each test."""
    from backend.models.settings import Settings
    from backend.models.knowledge_base import KnowledgeBase
    from backend.models.writing_profile import WritingProfile
    from backend.models.conversation import Conversation
    from backend.models.moderation import ModerationRecord

    with SessionLocal() as db:
        for model in (Conversation, KnowledgeBase, WritingProfile, Settings, ModerationRecord):
            for row in db.query(model).all():
                db.delete(row)
            db.commit()
    yield
    with SessionLocal() as db:
        for model in (Conversation, KnowledgeBase, WritingProfile, Settings, ModerationRecord):
            for row in db.query(model).all():
                db.delete(row)
            db.commit()