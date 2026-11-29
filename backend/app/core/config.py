from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "LeetCoach API"
    environment: str = "development"
    database_url: str = "sqlite:///./leetcoach.db"
    redis_url: str = "redis://localhost:6379/0"

    # Encrypts users' LeetCode cookies stored in the database (Fernet key).
    encryption_key: str | None = None

    # Optional: YOUR LeetCode cookies, for full-history sync from the terminal script.
    leetcode_session: str | None = None
    leetcode_csrf_token: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
