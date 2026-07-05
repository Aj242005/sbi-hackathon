"""
Project SANJOG — Application Configuration
Loads all settings from environment variables using pydantic-settings.
"""

from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field
from functools import lru_cache

# Resolve .env file path: check current dir, parent dir, and grandparent
_this_dir = Path(__file__).resolve().parent  # app/
_backend_dir = _this_dir.parent  # backend/
_project_root = _backend_dir.parent  # sbi/

_env_file = None
for candidate in [_project_root / ".env", _backend_dir / ".env", Path(".env")]:
    if candidate.exists():
        _env_file = str(candidate)
        break


class Settings(BaseSettings):
    """Central configuration loaded from .env file or environment variables."""

    # --- Application ---
    app_name: str = "Project SANJOG"
    debug: bool = Field(default=False, alias="DEBUG")

    # --- Gemini API ---
    google_api_key: str = Field(..., alias="GOOGLE_API_KEY")
    openrouter_api_key: str | None = Field(default=None, alias="OPENROUTER_API_KEY")

    # --- PostgreSQL ---
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_user: str = Field(default="sanjog_user", alias="POSTGRES_USER")
    postgres_password: str = Field(default="sanjog_pass", alias="POSTGRES_PASSWORD")
    postgres_db: str = Field(default="sanjog", alias="POSTGRES_DB")

    # --- Redis ---
    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    redis_token_db: int = Field(default=1, alias="REDIS_TOKEN_DB")

    # --- ChromaDB ---
    chroma_host: str = Field(default="localhost", alias="CHROMA_HOST")
    chroma_port: int = Field(default=8000, alias="CHROMA_PORT")

    # --- JWT ---
    jwt_secret: str = Field(..., alias="JWT_SECRET")
    jwt_access_token_expiry_minutes: int = Field(default=30, alias="JWT_ACCESS_TOKEN_EXPIRY_MINUTES")
    jwt_refresh_token_expiry_days: int = Field(default=7, alias="JWT_REFRESH_TOKEN_EXPIRY_DAYS")

    # --- CORS ---
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000",
        alias="CORS_ORIGINS",
    )

    @property
    def database_url(self) -> str:
        """Async PostgreSQL connection URL for SQLAlchemy."""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_sync_url(self) -> str:
        """Sync PostgreSQL connection URL (for seed scripts)."""
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    model_config = {
        "env_file": _env_file,
        "env_file_encoding": "utf-8",
        "extra": "ignore",
        "populate_by_name": True,
    }


@lru_cache()
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
