from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "LeetCoach API"
    environment: str = "development"
    database_url: str = "sqlite:///./leetcoach.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
