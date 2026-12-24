from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: str = Field(default="development", validation_alias="ENV")
    database_url: str = "postgresql+asyncpg://localhost:5432/nova_mas"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret_key: SecretStr | None = None
    otp_hash_secret: SecretStr | None = None
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_minutes: int = Field(default=20, ge=15, le=30)
    refresh_token_days: int = Field(default=14, ge=7, le=30)
    frontend_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    google_client_id: str | None = None

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from_email: str | None = None
    smtp_starttls: bool = True
    smtp_use_tls: bool = False

    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_from_number: str | None = None

    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"

    @property
    def is_development(self) -> bool:
        return self.env.lower() == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
