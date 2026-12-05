from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/online_judge.db"
    storage_dir: Path = Path("./data/objects")
    admin_password: str = Field(min_length=1)
    auth_secret: str = Field(min_length=32)
    judge_secret: str = Field(min_length=32)
    access_token_minutes: int = 720
    cors_origins: str = "http://localhost:5173"
    max_zip_bytes: int = 50 * 1024 * 1024
    max_testcases_per_problem: int = Field(default=30, ge=1, le=1000)
    max_pdf_bytes: int = 15 * 1024 * 1024
    max_pdf_pages: int = 50
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"


@lru_cache
def get_settings() -> Settings:
    return Settings()
