from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/online_judge.db"
    storage_dir: Path = Path("./data/objects")
    admin_password: str = ""
    auth_secret: str = Field(min_length=32, validation_alias=AliasChoices("SECRET_KEY", "AUTH_SECRET"))
    judge_secret: str = Field(min_length=32)
    access_token_minutes: int = 10080
    cookie_secure: bool = False
    admin_email: str = ""
    google_client_id: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = Field(default="", validation_alias=AliasChoices("GMAIL_USER", "SMTP_USER"))
    smtp_password: str = Field(default="", validation_alias=AliasChoices("GMAIL_APP_PASSWORD", "SMTP_PASSWORD"))
    smtp_from: str = ""
    app_name: str = "PandaCode"
    login_url: str = "http://localhost:5173/login"
    cors_origins: str = "http://localhost:5173"
    max_zip_bytes: int = 50 * 1024 * 1024
    max_testcases_per_problem: int = Field(default=30, ge=1, le=1000)
    max_pdf_bytes: int = 15 * 1024 * 1024
    max_pdf_pages: int = 50
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"

    @field_validator("auth_secret", "judge_secret")
    @classmethod
    def reject_placeholder_secrets(cls, value: str) -> str:
        if value.strip().lower().startswith("replace-with"):
            raise ValueError("Secrets must be replaced with unique, private values before startup.")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
