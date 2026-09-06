"""Application configuration loaded from environment variables / .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    app_name: str = "Chatflow Assistant"
    version: str = "1.1.0"

    # Environment
    app_env: str = "development"
    log_level: str = "INFO"

    # Database
    database_url: str = "sqlite:///./chatflow.db"

    # CORS
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    # Default behavior
    default_tone: str = "Friendly"
    default_response_length: str = "Medium"
    temperature: float = 0.8
    default_countdown_seconds: int = 5
    default_typing_interval: float = 0.01
    autotype_enabled: bool = False
    theme: str = "dark"

    # Security
    max_context_length: int = 20000
    max_reply_length: int = 12000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()