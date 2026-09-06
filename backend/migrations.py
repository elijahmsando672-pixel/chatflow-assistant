"""Lightweight migrations for local SQLite development.

The project does not use Alembic; these helpers add missing columns to existing
tables without destroying user data. Each migration is idempotent.
"""
from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


def _get_columns(engine: Engine, table: str) -> set[str]:
    inspector = inspect(engine)
    try:
        cols = inspector.get_columns(table)
    except Exception:
        return set()
    return {c["name"] for c in cols}


def _add_column(engine: Engine, table: str, column: str, ddl_type: str, default: str | None = None) -> None:
    stmt = f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"
    if default is not None:
        stmt += f" DEFAULT {default}"
    with engine.begin() as conn:
        conn.execute(text(stmt))
    logger.info("Migration: added column %s.%s", table, column)


def run_migrations(engine: Engine) -> None:
    """Idempotently migrate the schema to match the current ORM models."""
    # knowledge_base: instructions -> guidelines / custom_instructions migration
    kb_cols = _get_columns(engine, "knowledge_base")
    if "knowledge_base" in _get_columns(engine, "knowledge_base") or kb_cols:
        if "instructions" in kb_cols and "guidelines" not in kb_cols:
            _add_column(engine, "knowledge_base", "guidelines", "TEXT", "''")
        if "frequently_used_phrases" not in kb_cols:
            _add_column(engine, "knowledge_base", "frequently_used_phrases", "TEXT", "''")
        if "custom_instructions" not in kb_cols:
            _add_column(engine, "knowledge_base", "custom_instructions", "TEXT", "''")

        # Copy the old instructions content into guidelines once.
        if "instructions" in kb_cols:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE knowledge_base SET guidelines = instructions "
                        "WHERE guidelines = '' AND instructions != ''"
                    )
                )

    # app_settings: new columns for expanded settings
    setting_cols = _get_columns(engine, "app_settings")
    if setting_cols:
        if "temperature" not in setting_cols:
            _add_column(engine, "app_settings", "temperature", "FLOAT", "0.8")
        if "default_response_length" not in setting_cols:
            _add_column(engine, "app_settings", "default_response_length", "VARCHAR(20)", "'Medium'")
        if "emoji_preference" not in setting_cols:
            _add_column(engine, "app_settings", "emoji_preference", "VARCHAR(20)", "'Use sparingly'")
        if "preferred_style" not in setting_cols:
            _add_column(engine, "app_settings", "preferred_style", "VARCHAR(100)", "''")
        if "active_profile_id" not in setting_cols:
            _add_column(engine, "app_settings", "active_profile_id", "INTEGER")

    # conversations: updated_at for search/export ordering
    conv_cols = _get_columns(engine, "conversations")
    if conv_cols and "updated_at" not in conv_cols:
        _add_column(engine, "conversations", "updated_at", "DATETIME")
        with engine.begin() as conn:
            conn.execute(text("UPDATE conversations SET updated_at = created_at WHERE updated_at IS NULL"))